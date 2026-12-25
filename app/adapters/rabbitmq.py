from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Self

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractConnection


class RabbitMq:
    def __init__(self, connection: AbstractConnection, publisher_channel: AbstractChannel) -> None:
        self._connection = connection
        self._publisher_channel = publisher_channel

    @classmethod
    @asynccontextmanager
    async def connect(cls, broker_url: str, *, timeout_seconds: float = 5.0) -> AsyncIterator[Self]:
        connection = await aio_pika.connect(broker_url, timeout=timeout_seconds)
        async with connection:
            channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
            yield cls(connection, channel)

    async def declare_queue(self, queue_name: str) -> None:
        await self._publisher_channel.declare_queue(queue_name, durable=True)

    async def publish(
        self, *, queue_name: str, body: bytes, message_id: str, timeout_seconds: float = 5.0
    ) -> None:
        await self._publisher_channel.default_exchange.publish(
            aio_pika.Message(
                body=body,
                message_id=message_id,
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=queue_name,
            mandatory=True,
            timeout=timeout_seconds,
        )

    async def consume(
        self,
        queue_name: str,
        *,
        handler: Callable[[bytes], Awaitable[None]],
        requeue_on_error: bool,
    ) -> None:
        async with self._connection.channel() as channel:
            await channel.set_qos(prefetch_count=1)
            queue = await channel.declare_queue(queue_name, durable=True)
            async with queue.iterator() as messages:
                async for message in messages:
                    async with message.process(requeue=requeue_on_error):
                        await handler(message.body)
