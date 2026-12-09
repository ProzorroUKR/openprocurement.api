import unittest

from openprocurement.api.constants import KIND_PROCUREMENT_METHOD_TYPE_MAPPING
from openprocurement.api.tests.base import snitch
from openprocurement.tender.competitivedialogue.tests.base import (
    BaseCompetitiveDialogEUStage2WebTest,
    BaseCompetitiveDialogUAStage2WebTest,
    test_tender_cd_author,
    test_tender_cd_lots,
    test_tender_cdeu_stage2_config,
    test_tender_cdeu_stage2_data,
    test_tender_cdua_stage2_config,
    test_tender_cdua_stage2_data,
)
from openprocurement.tender.competitivedialogue.tests.stage2.tender_blanks import (  # CompetitiveDialogStage2EUResourceTest; TenderStage2UAResourceTest; CompetitiveDialogStage2ResourceTest
    create_tender_kind_details_inherited,
    dateModified_tender,
    get_tender,
    guarantee,
    invalid_procurementMethod,
    patch_not_author,
    patch_tender_1,
    patch_tender_eu,
    patch_tender_ua,
    tender_Administrator_change,
    tender_features,
    tender_not_found,
)
from openprocurement.tender.open.tests.above_threshold_ua.tender_blanks import (
    empty_listing as empty_listing_ua,  # TenderStage2UAResourceTest
)


class CompetitiveDialogStage2EUResourceTest(BaseCompetitiveDialogEUStage2WebTest):
    initial_auth = ("Basic", ("broker", ""))
    author_data = test_tender_cd_author
    initial_data = test_tender_cdeu_stage2_data
    initial_config = test_tender_cdeu_stage2_config
    initial_lots = test_tender_cd_lots
    allowed_proc_entity_kinds = KIND_PROCUREMENT_METHOD_TYPE_MAPPING["competitiveDialogueEU.stage2"]

    def set_tender_status(self, tender, token, status):
        """the second stage tender is created in draft.stage2: the owner activates it"""
        if status == "active.tendering":
            self.tender_id, self.tender_token = tender["id"], token
            return self.set_status("active.tendering")

    test_invalid_procurementMethod = snitch(invalid_procurementMethod)
    test_get_tender = snitch(get_tender)
    test_tender_features = snitch(tender_features)
    test_patch_tender = snitch(patch_tender_1)
    test_patch_tender_eu = snitch(patch_tender_eu)
    test_dateModified_tender = snitch(dateModified_tender)
    test_tender_not_found = snitch(tender_not_found)
    test_guarantee = snitch(guarantee)
    test_tender_Administrator_change = snitch(tender_Administrator_change)
    test_patch_not_author = snitch(patch_not_author)
    test_create_tender_kind_details_inherited = snitch(create_tender_kind_details_inherited)


class TenderStage2UAResourceTest(BaseCompetitiveDialogUAStage2WebTest):
    initial_data = test_tender_cdua_stage2_data
    initial_config = test_tender_cdua_stage2_config
    author_data = test_tender_cd_author
    initial_lots = test_tender_cd_lots
    allowed_proc_entity_kinds = KIND_PROCUREMENT_METHOD_TYPE_MAPPING["competitiveDialogueUA.stage2"]

    def set_tender_status(self, tender, token, status):
        """the second stage tender is created in draft.stage2: the owner activates it"""
        if status == "active.tendering":
            self.tender_id, self.tender_token = tender["id"], token
            return self.set_status("active.tendering")

    test_invalid_procurementMethod = snitch(invalid_procurementMethod)
    test_empty_listing = snitch(empty_listing_ua)
    test_get_tender = snitch(get_tender)
    test_tender_features = snitch(tender_features)
    test_patch_tender = snitch(patch_tender_1)
    test_patch_tender_ua = snitch(patch_tender_ua)
    test_dateModified_tender = snitch(dateModified_tender)
    test_tender_not_found = snitch(tender_not_found)
    test_guarantee = snitch(guarantee)
    test_tender_Administrator_change = snitch(tender_Administrator_change)
    test_patch_not_author = snitch(patch_not_author)
    test_create_tender_kind_details_inherited = snitch(create_tender_kind_details_inherited)


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
