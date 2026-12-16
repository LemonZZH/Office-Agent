"""Template registry and declarative PPTX/DOCX/XLSX workspace composers."""

from backend.templates.registry import (
    BUILTIN_TEMPLATES,
    create_custom_template,
    delete_custom_template,
    get_default_template,
    get_template,
    list_templates,
    normalize_hex,
    save_template_from_workspace,
)
from backend.templates.pptx_composer import (
    SUPPORTED_LAYOUTS,
    compose_pptx_workspace,
    patch_pptx_slide,
    retheme_workspace,
)
from backend.templates.office_composers import (
    compose_docx_workspace,
    compose_xlsx_workspace,
    inspect_workspace_artifact,
    patch_docx_section,
    patch_xlsx_workbook,
)
from backend.templates.versioning import (
    create_version_snapshot,
    diff_versions,
    list_versions,
    restore_version_snapshot,
)

__all__ = [
    "BUILTIN_TEMPLATES",
    "SUPPORTED_LAYOUTS",
    "compose_docx_workspace",
    "compose_pptx_workspace",
    "compose_xlsx_workspace",
    "create_custom_template",
    "create_version_snapshot",
    "delete_custom_template",
    "diff_versions",
    "get_default_template",
    "get_template",
    "inspect_workspace_artifact",
    "list_templates",
    "list_versions",
    "normalize_hex",
    "patch_docx_section",
    "patch_pptx_slide",
    "patch_xlsx_workbook",
    "restore_version_snapshot",
    "retheme_workspace",
    "save_template_from_workspace",
]
