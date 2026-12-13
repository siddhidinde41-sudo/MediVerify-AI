"""Barcode decoding wrapper with a safe fallback when system libraries are absent."""


def decode_barcode(image):
    """Return decoded barcode values. An unavailable decoder returns an empty list."""
    try:
        from pyzbar.pyzbar import decode

        results = decode(image)
        return [
            {"data": item.data.decode("utf-8", errors="replace"), "type": item.type}
            for item in results
        ]
    except Exception:
        return []
