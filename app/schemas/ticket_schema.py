from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TicketCategory = Literal[
    "IT",
    "HARDWARE",
    "NETWORK",
    "SOFTWARE",
    "FACILITIES",
    "OTHER",
]
TicketPriority = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
TicketStatus = Literal[
    "OPEN",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "CLOSED",
]


class TicketBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TicketCreate(TicketBase):
    title: str = Field(min_length=5, max_length=150)
    description: str = Field(min_length=10, max_length=2000)
    category: TicketCategory
    priority: TicketPriority = "MEDIUM"


class TicketUpdate(TicketBase):
    title: str | None = Field(default=None, min_length=5, max_length=150)
    description: str | None = Field(default=None, min_length=10, max_length=2000)
    category: TicketCategory | None = None
    priority: TicketPriority | None = None


class TicketStatusUpdate(TicketBase):
    status: TicketStatus


class TicketAssignment(TicketBase):
    technician_id: str = Field(min_length=1)
