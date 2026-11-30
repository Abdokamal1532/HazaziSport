# apps/core

Foundational shared utilities for Hazazi Sport's Django MVT Sports Content module:
- Abstract model mixins (`TimeStampedModel`, `AuditedModel`, `ExternalIdsMixin` including `sportmonks_id`, `SyncTrackedMixin`).
- View access & audit mixins (`DashboardLoginMixin`, `DashboardPermissionMixin`, `AuditedFormMixin`).
- Name normalization (`utils/names.py`), template tags (`templatetags/ui_tags.py`), and `dashboard_context` processor.
