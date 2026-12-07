"""Synthetic dependency product for the W2-RG08 local-call witnesses. Names no real product."""


def parity(request):
    """The public programmatic surface ``parity``: classify one integer, refuse anything else."""
    value = request.get("value")
    if type(value) is not int:
        return {"status": "refused", "code": "NOT_AN_INTEGER"}
    return {"status": "ok", "parity": "even" if value % 2 == 0 else "odd"}
