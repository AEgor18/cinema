import json
from datetime import UTC, datetime

from app.adapters.rabbitmq import RabbitMq
from app.repositories.order_event_outbox import OrderEventOutboxRepository


class OrderEventPublisherService:
    def __init__(self, session_factory, publisher: RabbitMq) -> None:
        self._session_factory = session_factory
        self._publisher = publisher

    async def publish_once(self, queue_name: str) -> bool:
        async with self._session_factory.begin() as session:
            repository = OrderEventOutboxRepository(session)
            event = await repository.lock_next_unpublished()

            if event is None:
                return False

            data = {
                "event_id": str(event.id),
                "order_id": str(event.order_id),
                "event_type": event.event_type.value,
                "created_at": event.created_at.isoformat(),
            }

            await self._publisher.publish(
                queue_name=queue_name,
                body=json.dumps(data).encode("utf-8"),
                message_id=str(event.id),
            )

            await repository.mark_published(event_id=event.id, published_at=datetime.now(UTC))

            return True
