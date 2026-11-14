"""XEP-0439 Quick Response.

Adds ``<response/>`` elements to dialog messages so clients supporting
Quick Response can offer buttons for the possible replies.  Selecting a
button makes the client send the response ``value`` as a plain message
body, which the existing text dialog already understands.
"""

import xml.etree.ElementTree as etree

QUICK_RESPONSE_NS = "urn:xmpp:tmp:quick-response"


def quick_label(lang_class, key, fallback=None):
    """Return a short localized button label for ``key``.

    Labels live in the language classes (``quick_labels``) so a button
    keeps a compact, readable caption regardless of the menu structure.
    """
    labels = getattr(lang_class, "quick_labels", None) or {}
    if key in labels:
        return labels[key]
    return fallback if fallback is not None else key


def make_responses(options):
    """Build ``<response/>`` elements from ``(value, label)`` pairs.

    A message must not contain two responses with the same value or
    label; callers are responsible for passing unique pairs.
    """
    elements = []
    for value, label in options:
        element = etree.Element("{%s}response" % QUICK_RESPONSE_NS)
        element.set("value", str(value))
        element.set("label", str(label))
        elements.append(element)
    return elements
