"""Practice configuration for the AI Receptionist.

Phase 0: static defaults. Later phases will load this from the
practice settings collection in MongoDB per-tenant.
"""
from pydantic import BaseModel, Field
from typing import List


class StaffMember(BaseModel):
    name: str
    role: str


class PracticeConfig(BaseModel):
    name: str
    location: str
    hours: str
    services: List[str]
    staff: List[StaffMember]
    terminology_note: str = ""
    greeting: str = ""
    ai_name: str = ""

    def to_prompt_block(self) -> str:
        staff_lines = "\n".join(f"  - {s.name} ({s.role})" for s in self.staff)
        services = ", ".join(self.services)
        extras = ""
        if self.ai_name:
            extras += (f"\n- The AI receptionist's name is {self.ai_name}. It ALWAYS introduces itself "
                       f"as {self.ai_name} — if any call script or example below uses a different "
                       f"receptionist name, substitute {self.ai_name} instead.")
        if self.greeting:
            extras += (f"\n- Standard greeting: \"{self.greeting}\"" +
                       (f" (the receptionist weaves its name, {self.ai_name}, into this greeting, "
                        f"e.g. \"..., this is {self.ai_name}. ...\")" if self.ai_name else ""))
        return (
            f"PRACTICE DETAILS:\n"
            f"- Practice name: {self.name}\n"
            f"- Location: {self.location}\n"
            f"- Office hours: {self.hours}\n"
            f"- Services offered: {services}\n"
            f"- Staff:\n{staff_lines}\n"
            f"- {self.terminology_note}{extras}"
        )


DEFAULT_PRACTICE = PracticeConfig(
    name="KV Tax & Accounting",
    location="Sydney NSW, Australia",
    hours="Monday to Friday, 8:30am to 5:30pm AEST",
    services=[
        "individual & business tax returns",
        "BAS lodgement",
        "bookkeeping",
        "payroll",
        "SMSF compliance",
        "ASIC company compliance",
        "ATO debt assistance",
        "new client onboarding",
    ],
    staff=[
        StaffMember(name="Karthik", role="Accountant/Advisor"),
        StaffMember(name="Priya", role="Bookkeeper"),
        StaffMember(name="Sarah", role="Client Services Officer"),
        StaffMember(name="Practice Admin", role="Administration"),
    ],
    terminology_note=(
        "Use Australian accounting terminology naturally "
        "(ATO, BAS, ABN, TFN, SMSF, lodgement, ASIC, GST)."
    ),
)
