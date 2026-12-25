import asyncio

from app.adapters.rabbitmq import RabbitMq
from app.core.config import get_rabbitmq_settings, get_settings
from app.core.db import make_engine, make_session_factory
from app.services.order_event_publisher import OrderEventPublisherService


async def main():
    database_settings = get_settings()
    rabbitmq_settings = get_rabbitmq_settings()

    engine = make_engine(database_settings.database_url)

    try:
        factory = make_session_factory(engine)
        queue_name = "orders.event_publish"

        async with RabbitMq.connect(rabbitmq_settings.broker_url) as publisher:
            await publisher.declare_queue(queue_name)
            service = OrderEventPublisherService(factory, publisher)
            published = await service.publish_once(queue_name)
            print("Событие опубликовано" if published else "Outbox пуст")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
