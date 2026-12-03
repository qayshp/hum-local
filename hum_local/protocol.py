"""Normal-operation UUIDs and advertising fields from Android 2.27.0."""

import asyncio
from dataclasses import dataclass


def service(number: int) -> str:
    return f"{number:02x}000000-a1d0-4989-b640-cfb64e5c34e0"


def characteristic(group: int, number: int) -> str:
    return f"{number:02x}0000{group:02x}-55d0-4989-b640-cfb64e5c34e0"


async def read_parameter(client, opcode: int, *, timeout=5) -> bytes:
    """Send a one-byte parameter getter and await its matching notification."""
    channel = client.services.get_characteristic(characteristic(4, 2))
    if channel is None or not {"notify", "indicate"}.intersection(channel.properties):
        raise ValueError("The handle has no device-parameter notification channel.")
    if not {"write", "write-without-response"}.intersection(channel.properties):
        raise ValueError("The handle cannot receive a parameter query.")
    request = bytes([opcode])
    reply = asyncio.get_running_loop().create_future()

    def receive(_, data):
        if data[:1] == request and not reply.done():
            reply.set_result(bytes(data))

    async with asyncio.timeout(timeout):
        await client.start_notify(channel, receive)
        try:
            await client.write_gatt_char(channel, request, response="write" in channel.properties)
            return await reply
        finally:
            if client.is_connected:
                await client.stop_notify(channel)


DEVICE_SERVICE = service(4)
COMPANY_ID = 0x0460
SERVICES = {service(key): label for key, label in {
    1: "Sensors", 4: "Device", 5: "Brushing records", 6: "Files",
}.items()}
CHARACTERISTICS = {
    characteristic(1, 1): "Raw sensor data",
    characteristic(1, 2): "Fusion data",
    characteristic(1, 3): "Detections",
    characteristic(1, 4): "Streaming control",
    characteristic(1, 6): "Sensors info",
    characteristic(4, 1): "Device versions",
    characteristic(4, 2): "Device parameters",
    characteristic(4, 3): "Connection interval",
    characteristic(5, 1): "Records status",
    characteristic(5, 2): "Record indication",
    characteristic(5, 3): "Pop record",
    characteristic(6, 1): "File command",
    characteristic(6, 2): "File data",
}

MODEL_NAMES = {
    1: "Connect M1", 2: "Connect E1", 3: "Connect E2 / hum electric",
    4: "Connect B1 / hum battery / Low Entry", 5: "Plaqless",
    6: "hum electric", 7: "hum battery / Low Entry", 8: "Glint",
    9: "Hilink", 10: "Low Entry", 11: "Pulse Adopt", 12: "Pulse Star",
}


@dataclass(frozen=True)
class Advertisement:
    model_code: int
    seamless_connection: bool

    @property
    def model(self) -> str:
        return MODEL_NAMES.get(self.model_code, "Unidentified model")


def parse_advertisement(company_id: int, payload: bytes) -> Advertisement | None:
    """Bleak removes the two company-ID bytes from the manufacturer field."""
    if company_id != COMPANY_ID or len(payload) < 6:
        return None
    return Advertisement(model_code=payload[5], seamless_connection=bool(payload[0]))
