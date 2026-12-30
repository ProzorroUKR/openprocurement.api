import standards

from openprocurement.api.constants import FrameworkType

AUTHORIZED_CPB = standards.load("organizations/authorized_cpb.json")
MARKET_ADMINISTRATOR_IDS = frozenset(
    cpb["identifier"]["id"] for cpb in AUTHORIZED_CPB if cpb["active"] and cpb.get("marketAdministrator")
)

CANCELLATION_REASONS = {
    reason: desc["title_uk"]
    for reason, desc in standards.load("codelists/frameworks/cancellation_reason_type.json").items()
}
# the reason of the cancellation made by the system itself, not by the framework owner
AUTO_CANCELLATION_REASON_TYPE = "insufficientSubmissions"

MIN_QUALIFICATION_DURATION = 365
MAX_QUALIFICATION_DURATION = 1461
ENQUIRY_PERIOD_DURATION = 10
SUBMISSION_STAND_STILL_DURATION = 30
MIN_TENDERING_DURATION = 30
ENQUIRY_PERIOD_REGULATION = 10
TENDER_COMPLAIN_REGULATION = 4
MIN_TENDERING_DURATION_AFTER_CHANGES = 14
CHANGE_COMPLAIN_DURATION = 10
CANCELLATION_COMPLAIN_DURATION = 10

# the framework types that do not exist before LAW_4888_TENDERS_FROM
LAW_4888_FRAMEWORK_TYPES_ENABLED = [
    FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
]

# which period calculations use working days; calendar days everywhere otherwise
DEFAULT_WORKING_DAYS_CONFIG = {
    "enquiryPeriodDuration": True,
    "clarificationUntilDuration": True,
    "qualificationComplainDuration": False,
    "minSubmissionsNumberDays": False,
    "submissionStandStillDuration": False,
    "enquiryPeriodRegulation": False,
    "tenderComplainRegulation": False,
    "minTenderingDurationAfterChanges": False,
    "changeComplainDuration": False,
    "cancellationComplainDuration": False,
}
ELECTRONIC_CATALOGUE_WORKING_DAYS_CONFIG = {
    "enquiryPeriodDuration": True,
    "clarificationUntilDuration": True,
    "qualificationComplainDuration": False,
    "minSubmissionsNumberDays": True,
    "submissionStandStillDuration": False,
    "enquiryPeriodRegulation": False,
    "tenderComplainRegulation": False,
    "minTenderingDurationAfterChanges": False,
    "changeComplainDuration": False,
    "cancellationComplainDuration": False,
}
IFI_WORKING_DAYS_CONFIG = {
    "enquiryPeriodDuration": False,
    "clarificationUntilDuration": True,
    "qualificationComplainDuration": False,
    "minSubmissionsNumberDays": False,
    "submissionStandStillDuration": False,
    "enquiryPeriodRegulation": False,
    "tenderComplainRegulation": False,
    "minTenderingDurationAfterChanges": False,
    "changeComplainDuration": False,
    "cancellationComplainDuration": False,
}

MILESTONE_CONTRACT_STATUSES = {
    "ban": "suspended",
    "terminated": "terminated",
}

AGREEMENT_TERMINATION_DETAILS_NOT_ENOUGH_SUBMISSIONS = (
    "Відмінено електронною системою через недостатню кількість заявок"
)
AGREEMENT_TERMINATION_DETAILS_FRAMEWORK_CANCELLED = "Відмінено через відміну відбору"
