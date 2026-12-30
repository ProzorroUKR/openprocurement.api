from typing import Any, Literal

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.models.cancellation import Cancellation
from openprocurement.framework.core.procedure.models.change import TenderingChange
from openprocurement.framework.core.procedure.models.framework import (
    Framework as BaseFramework,
)
from openprocurement.framework.core.procedure.models.framework import (
    PatchActiveFramework as BasePatchActiveFramework,
)
from openprocurement.framework.core.procedure.models.framework import (
    PatchFramework as BasePatchFramework,
)
from openprocurement.framework.core.procedure.models.framework import (
    PatchTenderingFrameworkMixin,
    TenderingFrameworkMixin,
    TenderingFrameworkStatus,
)
from openprocurement.framework.core.procedure.models.framework import (
    PostFramework as BasePostFramework,
)
from openprocurement.framework.core.procedure.models.item import MarketplaceItem
from openprocurement.framework.core.procedure.models.organization import (
    PatchActiveProcuringEntity,
    PatchProcuringEntity,
    ProcuringEntity,
)
from openprocurement.framework.dynamicpurchasingsystem.constants import DPSFrameworkType


class PostFramework(TenderingFrameworkMixin, BasePostFramework):
    frameworkType: DPSFrameworkType = FrameworkType.DYNAMIC_PURCHASING_SYSTEM
    procuringEntity: ProcuringEntity
    items: list[MarketplaceItem] | None = None


class PatchFramework(PatchTenderingFrameworkMixin, BasePatchFramework):
    status: Literal["draft", "active.tendering"] | None = None
    procuringEntity: PatchProcuringEntity | None = None
    items: list[MarketplaceItem] | None = None


class Framework(TenderingFrameworkMixin, BaseFramework):
    frameworkType: DPSFrameworkType = FrameworkType.DYNAMIC_PURCHASING_SYSTEM
    status: TenderingFrameworkStatus = "draft"
    procuringEntity: ProcuringEntity
    items: list[MarketplaceItem] | None = None
    changes: list[TenderingChange] | None = None
    cancellations: list[Cancellation] | None = None
    complaints: list[Any] | None = None


class PatchActiveFramework(BasePatchActiveFramework):
    procuringEntity: PatchActiveProcuringEntity | None = None
