"""Minimal stdlib ElementTree adapter matching the lxml.etree API used by rs_validate_fonts."""
import xml.etree.ElementTree as ET


class XMLSyntaxError(Exception):
    pass


def parse(source):
    try:
        return ET.parse(source)
    except ET.ParseError as exc:
        raise XMLSyntaxError(str(exc)) from exc


class QName:
    def __init__(self, element_or_tag):
        tag = element_or_tag.tag if hasattr(element_or_tag, "tag") else element_or_tag
        self.localname = tag.split("}")[-1] if isinstance(tag, str) else ""
