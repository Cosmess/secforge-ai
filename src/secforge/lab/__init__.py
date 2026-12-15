"""Laboratório sintético local."""

from secforge.lab.chat import LAB_HOST, LAB_TRIGGER, LAB_URL, LabChat, LabMode
from secforge.lab.scope import lab_policy_engine, lab_scope_approval

__all__ = [
    "LAB_HOST",
    "LAB_TRIGGER",
    "LAB_URL",
    "LabChat",
    "LabMode",
    "lab_policy_engine",
    "lab_scope_approval",
]
