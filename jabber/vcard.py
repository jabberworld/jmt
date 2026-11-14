"""vCard responses for the transport and its mail-account contacts."""

import base64
import xml.etree.ElementTree as etree

from jabber.gateway import gateway_address
from model import account as model

VCARD_NS = "vcard-temp"
TRANSPORT_NICKNAME = "Jabber Mail Transport"

TRANSPORT_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAZCAYAAABQDyyRAAAEWElEQVR42s2WA5gbTQCG/9q2bdu2bdu2bdtG0s1lw7Ndt+dcbffukt3hBv+mOPuq73kWw+8dz3//jNzCcaYDPmDsKCXVtL0mPteJpt11LD7oFz1Y0+UG1ezzgeeuBICCccy9PpgyzbDll7e9ajIvtBdMh/3x5yN+9PNRP0F8jL/s2elBo1peNVrWOOGP8jBYIBrA7rnQoD8jmLtLKZqspMRBx4/41T3s+yQq33JH6N1RYiRtJUbTAV+4Nzpxiy8Y3/k6sZwKRBOHyVD4BIVAXB6Dkb/KPPQjV3K9E7jT/rqApzroBy9yJhGTlUAVnWGpu358Nym1KF+au6x1/lx2iAzqpigp9XrKj8qoudPjz3nmaqFTh2sUT9AaBj6EQqaVbiRirJyPAVjsoR/fVQRQvzR1sYZXO38qM4iBuukqQt0eg4HpNXd+zOUdr+SU4gTEY1XcgG9AH4RMq9xoYgAkGsCqZc4RZfrYkLDhcvr10l2uWVrNl7jos49VQEW7awQN13D9f8Z7vseZ1ruilAGsWuhiKN2LIaHdpMaXU+xwldSaL/M0ZB/KAqbNNYwGspH94qy49yjTBpdUAlg1xyGyVE+GhHQRIabacVVTMl/uFpV9uBzJ+kix5cxtbkl0QqoAXogAiWianb5UDwkJ7i4hrxY6gWpJt5zPPoxF8r6iORsEDxoozJxqgG4igMYKkIT2e3Plh8rIk75S8mqxE6geP32TtyHHGDXH9rkOLIpAeOgLwdHmqQd4bgVIWmwo36eXlFp6Mfj1UseoaIidvpE5pqh5RQtxlzvog9SfeZLpZ9ovA9jvF1lyNIuCxyiMxhlKYujFgDczXLk6G3xAgclqoOzNYPM6F4S7MBTOcuJ6pQ/gWeIA+++BUqOVOHgcSwStDk7we8l1m6dFkZ2l2DxQRky9pNgofcDtD/mor77JHb7qKiFwniPX+5cA7L8PSo1Vk5BxcizYhfHjf8Zfvful2FEfsHmPB3/M7rGh/3uAv3V7wHtUdYMLeNlFSuACF75vmgDU8QBOPASlJ6tR6BiWUmUIPy61+8C997TKBlf0ousNiha5olTuA/EATgeAMlM1OGyUDaFsgGFsWnfCu+/0VdY5g+fdGYJWu3P90wRwJcAgmhPdEBuBMgH8mP/SqdtvQeV1zvB5T0ZA67zAgCQBlvw8jMRVcDWYlJ2ppbohjEAv3wMZPg39X3OVVjuAZyIE3u4LB975KmRaHx9gkzc/vrNEsEjD6MSZtjR8iEwgl+/yv+w+4PvKUHGlA3ja7wbBu7z1g1c7oojxLIwBcH6BO/WUUPNolqKhjEDO3gS//Ebk+UJfcbkDfDqAoUQ83EyH/PG56MTdd1CmjR7wWtNrJssIGxIu0p2cqPj1z3QVsG8leszQkE+335PacWftRz7PYT+weZ4WB25wgsLPZ/23B/2SZ40D/DLHDp93fMKL5klIF4mzBn5BuQO+fn8efMa/7NF9gTnj+/0P12h60qx426AAAAAASUVORK5CYII="
)


class VCardHandler:

    def __init__(self, component):
        self.component = component

    async def handle(self, iq):
        if iq["type"] != "get":
            return

        to_jid = iq["to"]
        if to_jid.bare == self.component.boundjid.bare:
            nickname = TRANSPORT_NICKNAME
        else:
            account = model.get_account_by_jid(
                to_jid.bare, str(iq["from"].bare))
            if account is not None:
                nickname = account.get_label()
            else:
                nickname = gateway_address(to_jid)
            if nickname is None:
                self._send_error(iq)
                return

        reply = iq.reply()
        vcard = etree.SubElement(reply.xml, "{%s}vCard" % VCARD_NS)
        etree.SubElement(vcard, "{%s}FN" % VCARD_NS).text = nickname
        etree.SubElement(vcard, "{%s}NICKNAME" % VCARD_NS).text = nickname
        photo = etree.SubElement(vcard, "{%s}PHOTO" % VCARD_NS)
        etree.SubElement(photo, "{%s}TYPE" % VCARD_NS).text = "image/png"
        etree.SubElement(photo, "{%s}BINVAL" % VCARD_NS).text = base64.b64encode(
            TRANSPORT_PNG).decode("ascii")
        reply.send()

    def _send_error(self, iq):
        reply = iq.reply()
        reply["error"]["type"] = "cancel"
        reply["error"]["condition"] = "item-not-found"
        reply.send()
