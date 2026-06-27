from datetime import datetime
from typing import Any, Callable, Dict, List
from pydantic import BaseModel, Field

class Event(BaseModel):
    """Schema for system events published through the ingestion queue."""
    type: str = Field(..., description="The event classification type (e.g. 'repo_changed', 'adr_modified')")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Time when the event was generated")
    payload: Dict[str, Any] = Field(default_factory=dict, description="Custom metadata attributes for the event payload")


class EventQueue:
    """
    Lightweight synchronous event dispatcher for coordinating ingestion pipeline tasks.
    """
    def __init__(self):
        self._subscribers: Dict[str, List[Callable[[Event], None]]] = {}

    def subscribe(self, event_type: str, callback: Callable[[Event], None]) -> None:
        """Registers a callback subscriber for a specific event type."""
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)

    def publish(self, event: Event) -> None:
        """Synchronously dispatches the event to all registered subscribers."""
        subscribers = self._subscribers.get(event.type, [])
        for callback in subscribers:
            try:
                callback(event)
            except Exception as e:
                # Log the error but continue dispatching to other subscribers
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Error executing callback in subscriber for event {event.type}: {e}")
