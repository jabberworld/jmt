"""Small helpers to manipulate XML trees (XEP-0004 data forms)."""

import logging

import xml.etree.ElementTree as etree

log = logging.getLogger("jmt.xmlhelpers")

DATA_NS = "jabber:x:data"


def parse_form_values(x_element):
    """Parse an ``x`` data-form element into ``{var: [value, ...]}``."""
    values = {}
    for field in x_element.findall("{%s}field" % DATA_NS):
        var = field.get("var")
        if var is None:
            continue
        raw = [v.text or "" for v in field.findall("{%s}value" % DATA_NS)]
        values[var] = raw
    return values


def parse_form_single(x_element, var, default=None):
    """Return the first value of ``var`` in a submitted form."""
    values = parse_form_values(x_element)
    seq = values.get(var)
    if not seq:
        return default
    return seq[0]


def make_subquery(root, ns):
    """Find or create a child ``<query>`` element under ``root``."""
    query = root.find("{%s}query" % ns)
    if query is None:
        query = etree.SubElement(root, "{%s}query" % ns)
    return query


def set_text(root, ns, tag, text):
    """Create/set the text of a child element ``tag`` under ``root``."""
    el = root.find("{%s}%s" % (ns, tag))
    if el is None:
        el = etree.SubElement(root, "{%s}%s" % (ns, tag))
    el.text = text


def node_to_string(node):
    try:
        return etree.tostring(node, encoding="unicode")
    except Exception:
        return str(node)