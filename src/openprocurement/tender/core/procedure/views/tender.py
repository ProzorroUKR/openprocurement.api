import logging

from cornice.resource import resource
from pyramid.security import Allow, Everyone

from openprocurement.api.database import atomic_transaction
from openprocurement.api.mask_deprecated import mask_object_data_deprecated
from openprocurement.api.utils import (
    context_unpack,
    json_view,
    request_fetch_agreement,
    request_init_tender,
    update_logging_context,
)
from openprocurement.api.views.base import (
    MongodbResourceListing,
    RestrictedResourceListingMixin,
)
from openprocurement.tender.core.procedure.mask import TENDER_MASK_MAPPING
from openprocurement.tender.core.procedure.schema.ocds import ocds_format_tender
from openprocurement.tender.core.procedure.serializers.tender import (
    TenderBaseSerializer,
)
from openprocurement.tender.core.procedure.utils import (
    save_stage_2_tender,
    save_tender,
    set_ownership,
)
from openprocurement.tender.core.procedure.views.base import TenderBaseResource
from openprocurement.tender.core.utils import ProcurementMethodTypePredicate

LOGGER = logging.getLogger(__name__)


@resource(
    name="Tenders",
    path="/tenders",
    description="Tender listing",
    request_method=("GET",),  # all "GET /tenders" requests go here
)
class TendersListResource(RestrictedResourceListingMixin, MongodbResourceListing):
    listing_name = "Tenders"
    listing_default_fields = {
        "dateModified",
    }
    listing_allowed_fields = {
        "dateCreated",
        "dateModified",
        "tenderPeriod",
        "qualificationPeriod",
        "auctionPeriod",
        "awardPeriod",
        "status",
        "tenderID",
        "lots",
        "contracts",
        "agreements",
        "procuringEntity",
        "procurementMethodType",
        "procedure",
        "procurementMethod",
        "next_check",
        "mode",
        "stage2TenderID",
        "public_modified",
        "public_ts",
    }
    mask_deprecated_required_fields = {
        "is_masked",
        "procuringEntity",
    }
    mask_mapping = TENDER_MASK_MAPPING

    def __init__(self, request, context=None):
        super().__init__(request, context)
        self.db_listing_method = request.registry.mongodb.tenders.list

    def __acl__(self):
        acl = [
            (Allow, Everyone, "view_listing"),
        ]
        return acl

    def db_fields(self, fields):
        fields = super().db_fields(fields)
        return fields | self.mask_deprecated_required_fields

    def filter_results_fields(self, results, fields):
        for r in results:
            mask_object_data_deprecated(self.request, r)
        return super().filter_results_fields(results, fields)


class TendersResource(TenderBaseResource):
    serializer_class = TenderBaseSerializer

    @json_view(
        content_type="application/json",
        permission="create_tender",
    )
    def collection_post(self):
        self.state.validate_tender_post_request()
        update_logging_context(self.request, {"tender_id": "__new__"})
        tender = self.request.validated["data"]
        request_init_tender(self.request, tender, tender_src={})
        agreements = [tender["agreement"]] if tender.get("agreement") else tender.get("agreements")
        if agreements and "agreement" not in self.request.validated:
            request_fetch_agreement(self.request, agreements[0]["id"], raise_error=False)
        access = set_ownership(tender, self.request)
        self.state.on_post(tender)
        if save_tender(self.request, insert=True):
            LOGGER.info(
                "Created tender {} ({})".format(tender["_id"], tender["tenderID"]),
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "tender_create"},
                    {
                        "tender_id": tender["_id"],
                        "tenderID": tender["tenderID"],
                        "tender_mode": tender.get("mode"),
                    },
                ),
            )
            self.request.response.status = 201
            route_prefix = ProcurementMethodTypePredicate.route_prefix(self.request)
            self.request.response.headers["Location"] = self.request.route_url(
                "{}:Tenders".format(route_prefix),
                tender_id=tender["_id"],
            )
            return {
                "data": self.serializer_class(tender).data,
                "config": tender["config"],
                "access": access,
            }

    @json_view(permission="view_tender")
    def get(self):
        tender = self.request.validated["tender"]
        data = self.serializer_class(tender).data
        # convert to different schemas, for ex. OCDS-1.1
        # https://standard.open-contracting.org/latest/en/schema/release_package/
        schema = self.request.params.get("opt_schema", "")
        if "ocds" in schema.lower():
            if "plans" in data:
                plan_id = data["plans"][0]["id"]
                plan = self.request.registry.mongodb.plans.get(plan_id)
                if plan:
                    mask_object_data_deprecated(self.request, plan)  # war time measures
            else:
                plan = None
            data = ocds_format_tender(tender=data, tender_url=self.request.url, plan=plan)
            return data
        return {
            "data": data,
            "config": tender["config"],
        }

    @json_view(
        content_type="application/json",
        permission="edit_tender",
    )
    def patch(self):
        if self.state.is_tender_time_offset_patch_request():
            # sandbox: moving the tender virtual clock
            self.state.validate_tender_time_offset_patch_request()
            tender = self.request.validated["tender"] = self.request.validated["data"]
            if save_tender(self.request):
                self.LOGGER.info(
                    f"Updated tender {tender['_id']} time_offset",
                    extra=context_unpack(self.request, {"MESSAGE_ID": "tender_patch"}),
                )
            return {
                "data": self.serializer_class(tender).data,
                "config": tender["config"],
            }

        self.state.validate_tender_patch_request()
        updated = self.request.validated["data"]
        tender = self.request.validated["tender"]
        tender_src = self.request.validated["tender_src"]
        if updated:
            tender = self.request.validated["tender"] = updated
            self.state.validate_tender_patch(tender_src, tender)
            self.state.on_patch(tender_src, tender)
            stage_2_tender = self.request.validated.get("stage_2_tender")
            # keep only db writes inside the transaction: the time between save_data and commit
            # must be minimal, see docs/source/developers/projects/cdb/feed_ordering.rst
            with atomic_transaction(enabled=bool(stage_2_tender)):
                saved = save_tender(self.request)
                if saved and stage_2_tender:
                    save_stage_2_tender(stage_2_tender)

            if saved:
                if stage_2_tender:
                    self.LOGGER.info(
                        f"Successfully created tender stage2 id={stage_2_tender['_id']} "
                        f"from competitive dialogue id={updated['_id']}",
                        extra=context_unpack(
                            self.request,
                            {"MESSAGE_ID": "tender_create"},
                            {
                                "tender_id": stage_2_tender["_id"],
                                "tenderID": stage_2_tender["tenderID"],
                                "tender_mode": stage_2_tender.get("mode"),
                            },
                        ),
                    )
                self.LOGGER.info(
                    f"Updated tender {updated['_id']}",
                    extra=context_unpack(self.request, {"MESSAGE_ID": "tender_patch"}),
                )
        return {
            "data": self.serializer_class(tender).data,
            "config": tender["config"],
        }
