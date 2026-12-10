import unittest

from openprocurement.api.constants import KIND_PROCUREMENT_METHOD_TYPE_MAPPING
from openprocurement.api.tests.base import snitch
from openprocurement.tender.limited.tests.base import (
    BaseNegotiatedWithoutPriorNoticeWebTest,
    BaseTenderWebTest,
    test_lots,
    test_tender_negotiated_without_prior_notice_multilot_data,
    test_tender_negotiation_config,
    test_tender_negotiation_data,
    test_tender_negotiation_quick_config,
    test_tender_negotiation_quick_data,
    test_tender_reporting_data,
)
from openprocurement.tender.limited.tests.tender_blanks import (
    activate_tender,
    activate_tender_lots_required,
    cause_details_fields,
    changing_tender_after_award,
    create_negotiated_without_prior_notice_tender,
    create_negotiated_without_prior_notice_tender_invalid_config,
    create_tender,
    create_tender_accelerated,
    create_tender_accreditation,
    create_tender_before_law_4888,
    create_tender_generated,
    create_tender_invalid,
    create_tender_invalid_cause,
    create_tender_invalid_config,
    create_tender_invalid_procedure,
    field_relatedLot,
    field_relatedLot_negotiation,
    initial_lot_date,
    listing,
    listing_changes,
    multiple_awards_tender,
    patch_tender,
    patch_tender_with_active_award,
    patch_tender_with_pending_awards,
    reporting_contract_template_name_forbid,
    single_award_tender,
    tender_award_create,
    tender_cancellation,
    tender_cause,
    tender_cause_change_rationale_types_update,
    tender_cause_choices,
    tender_cause_desc,
    tender_cause_quick,
    tender_cause_reporting,
    tender_items_related_product,
    tender_items_unit_value,
    tender_items_unit_value_from_tender,
    tender_items_unit_value_with_lots,
    tender_negotiation_status_change,
    tender_set_fund_organizations,
    tender_status_change,
    tender_vat_not_included,
    tender_vat_not_included_before_constant,
    tender_with_main_procurement_category,
)
from openprocurement.tender.open.tests.above_threshold.tender_blanks import tender_finance_milestones
from openprocurement.tender.open.tests.above_threshold_ua.tender_blanks import empty_listing
from openprocurement.tender.open.tests.below_threshold.tender_blanks import (
    contract_template_name_set,
    create_tender_central,
    create_tender_central_invalid,
    create_tender_draft,
    create_tender_draft_without_items,
    create_tender_with_inn,
    create_tender_with_required_unit,
    dateModified_tender,
    get_tender,
    listing_draft,
    patch_items_related_buyer_id,
    patch_tender_draft,
    patch_tender_lots_none,
    tender_delivery_milestones,
    tender_funders,
    tender_milestones_required,
    tender_not_found,
    validate_procurement_entity_kind,
    validate_procurement_entity_kind_patch,
)


class AccreditationTenderTest(BaseTenderWebTest):
    initial_data = test_tender_reporting_data
    lots_allowed = False

    test_create_tender_accreditation = snitch(create_tender_accreditation)


class TenderTest(BaseTenderWebTest):
    initial_data = test_tender_reporting_data
    lots_allowed = False
    test_tender_set_fund_organizations = snitch(tender_set_fund_organizations)
    test_tender_cause = snitch(tender_cause_reporting)
    test_reporting_contract_template_name_forbid = snitch(reporting_contract_template_name_forbid)
    test_tender_cause_change_rationale_types_update = snitch(tender_cause_change_rationale_types_update)
    test_tender_items_unit_value = snitch(tender_items_unit_value)
    test_tender_items_unit_value_before_constant = snitch(tender_items_unit_value_from_tender)


class TenderResourceTest(BaseTenderWebTest):
    initial_data = test_tender_reporting_data
    lots_allowed = False
    allowed_proc_entity_kinds = KIND_PROCUREMENT_METHOD_TYPE_MAPPING["reporting"]

    test_empty_listing = snitch(empty_listing)
    test_listing = snitch(listing)
    test_tender_award_create = snitch(tender_award_create)
    test_listing_changes = snitch(listing_changes)
    test_listing_draft = snitch(listing_draft)
    test_create_tender_invalid = snitch(create_tender_invalid)
    test_create_tender_invalid_config = snitch(create_tender_invalid_config)
    test_field_relatedLot = snitch(field_relatedLot)
    test_create_tender_generated = snitch(create_tender_generated)
    test_create_tender_draft = snitch(create_tender_draft)
    test_create_tender_draft_without_items = snitch(create_tender_draft_without_items)
    test_create_tender = snitch(create_tender)
    test_create_tender_central = snitch(create_tender_central)
    test_create_tender_central_invalid = snitch(create_tender_central_invalid)
    test_get_tender = snitch(get_tender)
    test_patch_tender = snitch(patch_tender)
    patch_tender_draft = snitch(patch_tender_draft)
    test_dateModified_tender = snitch(dateModified_tender)
    test_tender_not_found = snitch(tender_not_found)
    test_tender_funders = snitch(tender_funders)
    test_tender_with_main_procurement_category = snitch(tender_with_main_procurement_category)
    test_tender_finance_milestones = snitch(tender_finance_milestones)
    test_create_tender_with_inn = snitch(create_tender_with_inn)
    test_create_tender_with_required_unit = snitch(create_tender_with_required_unit)
    test_patch_items_related_buyer_id = snitch(patch_items_related_buyer_id)
    test_validate_procurement_entity_kind = snitch(validate_procurement_entity_kind)
    test_validate_procurement_entity_kind_patch = snitch(validate_procurement_entity_kind_patch)
    test_tender_items_related_product = snitch(tender_items_related_product)


class TenderNegotiationResourceTest(TenderResourceTest):
    initial_data = test_tender_negotiation_data
    lots_allowed = True
    initial_lots = test_lots_data = test_lots
    initial_config = test_tender_negotiation_config
    allowed_proc_entity_kinds = KIND_PROCUREMENT_METHOD_TYPE_MAPPING["negotiation"]

    test_field_relatedLot = snitch(field_relatedLot_negotiation)
    test_changing_tender_after_award = snitch(changing_tender_after_award)
    test_initial_lot_date = snitch(initial_lot_date)
    test_patch_tender_lots_none = snitch(patch_tender_lots_none)
    test_tender_delivery_milestones = snitch(tender_delivery_milestones)
    test_contract_template_name_set = snitch(contract_template_name_set)
    test_tender_vat_not_included = snitch(tender_vat_not_included)
    test_tender_vat_not_included_before_constant = snitch(tender_vat_not_included_before_constant)
    test_tender_items_unit_value_with_lots = snitch(tender_items_unit_value_with_lots)


class TenderNegotiationQuickResourceTest(TenderNegotiationResourceTest):
    initial_data = test_tender_negotiation_quick_data
    lots_allowed = True
    initial_config = test_tender_negotiation_quick_config
    allowed_proc_entity_kinds = KIND_PROCUREMENT_METHOD_TYPE_MAPPING["negotiation.quick"]

    test_tender_delivery_milestones = snitch(tender_delivery_milestones)


class TenderProcessTest(BaseTenderWebTest):
    test_tender_status_change = snitch(tender_status_change)
    test_single_award_tender = snitch(single_award_tender)
    test_multiple_awards_tender = snitch(multiple_awards_tender)
    test_tender_cancellation = snitch(tender_cancellation)


class TenderNegotiationProcessTest(TenderProcessTest):
    initial_data = test_tender_negotiation_data
    lots_allowed = True
    initial_lots = test_lots
    initial_config = test_tender_negotiation_config

    test_tender_status_change = snitch(tender_negotiation_status_change)
    test_tender_cause = snitch(tender_cause)
    test_tender_cause_choices = snitch(tender_cause_choices)
    test_tender_cause_desc = snitch(tender_cause_desc)
    test_tender_milestones_required = snitch(tender_milestones_required)


class TenderNegotiationQuickProcessTest(TenderNegotiationProcessTest):
    initial_data = test_tender_negotiation_quick_data
    lots_allowed = True
    initial_config = test_tender_negotiation_quick_config

    test_tender_cause = snitch(tender_cause_quick)
    test_tender_cause_choices = snitch(tender_cause_choices)
    test_tender_cause_desc = snitch(tender_cause_desc)
    test_tender_milestones_required = snitch(tender_milestones_required)


class NegotiatedWithoutPriorNoticeTenderTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    allowed_proc_entity_kinds = ("authority", "general", "special", "defense")

    test_validate_procurement_entity_kind = snitch(validate_procurement_entity_kind)
    test_create_tender = snitch(create_negotiated_without_prior_notice_tender)
    test_create_tender_invalid_procedure = snitch(create_tender_invalid_procedure)
    test_create_tender_accelerated = snitch(create_tender_accelerated)
    test_cause_details_fields = snitch(cause_details_fields)
    test_create_tender_before_law_4888 = snitch(create_tender_before_law_4888)
    test_create_tender_invalid_config = snitch(create_negotiated_without_prior_notice_tender_invalid_config)
    test_create_tender_invalid_cause = snitch(create_tender_invalid_cause)


class NegotiatedWithoutPriorNoticeTenderActivationTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    test_activate_tender_lots_required = snitch(activate_tender_lots_required)
    test_activate_tender = snitch(activate_tender)


class NegotiatedWithoutPriorNoticeTenderDraftEditingTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    initial_data = test_tender_negotiated_without_prior_notice_multilot_data

    test_patch_tender_with_pending_awards = snitch(patch_tender_with_pending_awards)
    test_patch_tender_with_active_award = snitch(patch_tender_with_active_award)


class NegotiatedWithoutPriorNoticeItemsMarketObjectsTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    items_related_product_mixed_cpv_error = "CPV class of items (0913, 3319) should be identical"

    test_tender_items_related_product = snitch(tender_items_related_product)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderProcessTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeTenderTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeTenderActivationTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeTenderDraftEditingTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeItemsMarketObjectsTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
