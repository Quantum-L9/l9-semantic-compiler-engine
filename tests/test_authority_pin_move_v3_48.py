"""SCE-REL AUTHORITY-REPIN: the canonical Quantum-L9/.github pin moved 95015fcb -> 575ed15e.

575ed15e is .github main at #335, the commit that admits v3.48.0 (ADR-045). v3.48.0 changes only
semantics/ files this compiler does not consume, so every pinned catalog kept its bytes: the move
relabelled the authority. These tests prove that offline, from the real git objects of both
revisions (commit -> root tree -> semantics/ tree, each verified against its own object id).

SCE-REPIN moved the pin on to 88f6f96c (#349, admits v3.55.0, ADR-046;
tests/test_authority_pin_move_v3_55.py). 575ed15e is now a historical replay: 88f6f96c changes
binding_catalog.yaml, so 575ed15e (and 95015fcb, acbd296b, byte-identical to it) override exactly
that catalog with the 575ed15e bytes preserved under authority/replay/575ed15e/. The tests that
asserted 575ed15e as the current pin now assert exactly that, against the real 575ed15e objects
embedded below (moved here from test_product, which now carries 88f6f96c's).

The move on to 218057b0 (v3.62.0, tests/test_authority_pin_move_v3_62.py) changes
technology_capabilities.yaml as well, so 575ed15e, 95015fcb and acbd296b now also override that
catalog, with the 88f6f96c bytes preserved under authority/replay/88f6f96c/ (byte-identical at all
four revisions), and none of them resolves implementation_ir_v2.schema.yaml, first pinned at
218057b0.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _PIN_GIT_OBJECTS as _V3_47_GIT_OBJECTS
from test_authority_pin_move_v3_47 import (
    _PRIOR_PIN_OVERRIDES,
    _REPLAY_PINNED,
    _catalog_bytes,
    _replay_lock,
    _semantics_blobs,
)
from test_product import (
    _CANONICAL_GIT_OBJECTS,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "575ed15e534530ae9f94af3b50fbdd37a12535dc"
_PRIOR = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_REPLAY_ROOT = Path("authority/replay")
_575_REPLAY = _REPLAY_ROOT / "575ed15e"

# SCE-REPIN: the exact 575ed15e commit, root tree and semantics/ tree objects test_product carried
# until the move to 88f6f96c (byte-identical, moved here), so these claims stay verifiable against
# the revision they are about.
_PIN_GIT_OBJECTS = {
    "575ed15e534530ae9f94af3b50fbdd37a12535dc": (
        "eNp9lMnOo0YQgHPmKVrKZUbIP1uzJZMogG1sbMB457813Q3GNjRmM/bTh5lEySVKqVSHUn1S7ZgVRd4CSdbkn9qaUmAkokQlw0xNnBBF"
        "IYZIVVMTTV1VFZiIUBIVijQz4SpU07IFoiwqsqaNoRrFBpISmCLDVHSYGjqRtJRiHVKK8b/xuk4lESZJIiODYk0xEkRVXcGU6khSIdF0"
        "ScaIQ117YTVYZqOx6euel+CbIukQ6qbK4/pVtWwgLPuja2jdfJSsptX99ZHl7aVLPjArfgeSbmq6JkLNALw4Cod/FNvSGrh5u+gS8O1v"
        "7I//xbIqa/IMTL6LPXOXAdi4G7BbuoG1P2xnP/wc4MCzmWPbsmzHsiI78mrXDQ/O1pFQpHederjcLctS4iiy7MKb5sR1jINQnq/LZQ31"
        "9CkTDswYKj41bdo8XPiaX6Znn9YC6ezKPhFtC/me0k30yBtL6xW0HtByvz/udE9a5JJi6KXBAW+Yn5aW+ELC8fAIrXApb6zh6pzZbe9U"
        "y3WAzfuQHpMry4oSRv18Nrvfj8I0eRSSnWhBx4Gk6Z6rDUxIjCzCAq2/LdSUWtMqzWNkKxUSvPXiGaeX89u6nIXQO4gGIpBKQnaAQ7Pn"
        "QHm+wGHq2skunA+4JKioRf56fwTyEpNsbFqVLniT1cFFnat0Z1A5Zq9MW2tUp4ndqhxgcnRy985jVcKaX0DtceziR15CqyWBS7bB9SDt"
        "+GaLcltM2On64nlfWl3JScHyVAlPdw7cpEwoax6l1yxwUJTQ3j15fF7cdBQMMrOuZCMwp6WrcC3yC9E8PYP1cd36J70P9kWlcOOMTYpD"
        "3SAPv6aO6za3bY3oMRY1vy+kc/VaNJ81v39I7+5WC76S+pjfSxcKZa9w9MjiwMn9DIjQ+y42btjey4Wy1GaDdI7zqLfDleYGghK2gX6b"
        "97qH/FXr3WaC+lz0W/OYnl4+B9JPITsjdn6vP3vPuKVV3SOtrYgRkJtavIJr0c6PoWMOwhCdpajxt2/7+t5O+Xg6f0YXzIE4fld5FPRb"
        "P5grZLA2JoybLTZXaR3ZkvFmn8cK9wuhO8EOu/fBVXU2J6F73ZzTaWeMVQzxneyefFj5NXO8DLavN+XAb1Z/9Li/bmIWTP/7IrhxfTMK"
        "qu5+BzV9dLRpwc+KooK0ZgWIOlS2XTFZmwLKxtcgpCWZKNAQ+tFMECnypslZORm1QHnJcYTh5ktDixHLcfP1F4BRXb9Ar3xA40ME/xDg"
        "izXdTkSofgWsbBn4Tv8Kmq4aHwUltBlzkFXuT6f5jzA="
    ),
    "8b01e189f9cbd33d80e5960975534b04103ea69b": (
        "eNorKUpNVTA0NDVmMDEAAgW95JzE0pRUhihuX4vW6lk5Sjb/g549tgiL1/2Ua2hgYGZiAlSSn5JalJiUlFmiV5mYm8Oga9q8KyufY4v5"
        "s6vxXKGVz29ULrkNNS09sySjNIlhAWfvZb1TnNcmN6mv+Gct1b4yMt0eZhpQSWZ6Xn5RKoOE7cSbuz4vM/3bUJbr8M5qG8ekxZ+h5uRY"
        "MtRbr9sy53ShcuSJrweSnnT+FhENdITKlhWDnMSgl3c7aGbLk68rUp/0vU069PWzx5snMFtADs3JzAO6GOjgg9cu+JgEsh7cIN4QkH4+"
        "bvKzYPcdUIWO7q5+IcF6uSkMxTvmhd2f/GdOYdvOJUzmrdP0vzycDFXk7O/iGu/vFu/s7+cS6hwCUu2g87UxfM/c4j+X9+aI/jLnE2w1"
        "z4er9gsJ8nQKDfH0cwcpnXpD8smNE2eaXC1k15nMKohb7832HOIRH8v44LD4YGBwJObEh6UWFWfm56WmxAeXJienFhfnF8UHFOWnZeak"
        "FseXmcQbGRiZ6Roa6hoaMAhGbO3aqBc68V2+RPlyAzvhqQf87kIt9/F0dvULdmVIcppR7PudwXaOjZfGw3+PX075NF0EqsQ3MTsVZCrD"
        "h0m7XnSmW7Ge/bYwsaBJK1X7zoRPUDVBro4uvq4g12fOkF8icPb1UvZqttj5lX3ss2Zws8AUpRbk6+VmM+jsjGN9ueeJxcXS4o08FqyN"
        "984fvgdVEuzqHBrkGRIJMmkp41sn/7ldZVtLFzr2ShkzLTM7fwKmLDQgwD8IHLCSATNFMr9mvY+KU4r7LvPr1RFjRxOoqhB/F3+Qknu5"
        "3dfbfE7M36abvch1lSGPhfbjRZAATclPLmbQDmv0mejbc2LesWXnew5mMpQsmbkLakJOTq5eSUUJw4eS9W/Ci37pnnCRvPjD8oh392qz"
        "jxAT8guKGd63L36+++fng+VBO/r3ibz2+pmcex4iW5Cfk5mcmVrMsClhti9HfX2qTLTwF+/Vney3fXeXQZQUAQOlqKSYIWnubr86hrL5"
        "F1jNlXQvm+skvzyfBlVRCozRVKCSlkIFGYUDbszmD/+rHGnnn7EoRu4DRElxclFmAVDFvrvT3Bmnx4RouPic1Pt3N9BFreQ/VEVqbmJe"
        "SSbQu2efO17791pvtnbp43u1P4qmP1HunQZTU1KSmZdezPBya9/LOeYJp70vf9Iz5Y9LtZRPuw9VUlKUWJKaXsmQ1nblsMchRta4gIjQ"
        "O/abuQ66tnFDlJSk5hbkABUVM7A8S9qe5Tb9z4b3VjcfS6ZsNw1YlAQN2PL8ouy0nPxyXWCWSy1KS0xO1S1KTc8EGl8JzoGrnmm/9nSp"
        "MA/aI3pu/o953HM2M04BAKL0zxM="
    ),
    "cde741d6feeb2e9b2b75e3de7df87297e4238d96": (
        "eNqVmXkgVOsbx9VFliLJlsheZCkmRL+kRYWSaBXTMXNwMjNnOnNmGDRJlDa5SGWrKCRUl3IrSypatAhZSsuV6iaVSIj0O5iZZoZD9088"
        "38953ud93ud9nheKgKCWlZXFPLG5c+ZYEghaAAmFESIC+kIMFGGbsgEqRcxt+y6HlAupDZ8n6u19fNEdSbVUcOGZ+/iAJBQkEzFrAMVU"
        "JCKJAjOYCGjKIPmBVGCI8PLz0hLCvj1K4eFJKrmx5Xu/faav4hEQkh+EYhBMQ/RGQMCfiIIMlEiCqXSYAaEQTBNC0co1pG9OOK5Z8e9p"
        "R5n6STk5nLmkMVB0BN6G/VaUlMRRqkj1vmWxuNc0ekvVlh6lzzOmjkSCaChIoUC+II0E4rpleK05Mbn27UrZE5+9mu2fSpMmbYsZE4bj"
        "WMbUmqWK0rM7Vo/7GSu5OmDpl3Os+pFYdABFQYTGGFIRXJ3Qr+RL2hYPTTbeJCifLYkP8RxJhTApIFcSdeiZLiFi+tVxi4yrjtctvOXq"
        "Qz7Cl6CQD5YMRD8QIIMIkQqTQcqQakbVLZatdND+zhiVcTOel24rKxMPEVUJmIv9vfOCFBC7p3uP3KKMgAnHja+G5fHMmWRoIN3AQJDE"
        "HAgDXkT0t8X3VaLR31hSKsdZEht3BdTZ1fIZqB+MQChb8JsXLDj7piyfxMolZ1RUFh1h6oZ3/TXMHgEZMGXos3i7+kFT6cAlpVo5tTnN"
        "zqeOLA0zy/+iPBoHx31bjZ/mVgv2vQryQ/6QVLWWjT1RrcPFeEM0MkTzJZIAFKDAvkP2666KRz25XBHGmW5m114o8yDTOfcU154E0GAa"
        "RAIoRAbMREi8nZTwrQrfn+1NulGdZm3esu7+Ch29fr6CDnhDFGxxPGMFsTVGn8CZ7x8rf1dPeh8g0dixM0/UWHBZQyrZWK3eg/VlYeYH"
        "bbZ/ypwzt71xWgFPBQ+uAcCyGv2NzWyXPbPNYd2ydk+fE7tSFMr9N8jwfcX2AaIAPLUPxE9VvQOzbx/+Bo0nOl9pKFP7uz0s8v5uIRGW"
        "oySYhlUhEjqkWLN/ohU1JUI2duWVgjwHK/um22XBogo6wGDwvuDhuPa8mdH6qFOf45dWJV2V0SRU6IjaIyAJhOio0HK0+1y3Mo0Akz7j"
        "VEd3DifDV5f5QUAHM7DqiBMJZyDe8Uz3Gq21Xv1/ykbRXOS6bmQJSQczkgjSfCEaKLK8+JPNtUGTbiRMvhxS4vXCkPMmjRoyglY4ijoX"
        "Qc1xr5qe0vq8rTwmMI9sjOzYwBfRfGCECgzUJQgRcnPVBms5rR+3VB0C6GXU3iWmLTovNo6gEjh/3/TdrrlOWf7D2cgz2C44JYbmOYnz"
        "SzG4Cq5HFcpybyydzLXBhe1/wtsi4ps0tqzmWTIRBlYcfGEWVuQGvwDTQeyWGUg1OgXAIsIyx4vssUK52ueR73LOXZ4gPtNCd9948bs+"
        "XCwZpIM0MlZ/2cSBugiibDovPJG9685o7UlPVsgdF5uRrbLBP7e8lK9CINZIiblzXmvv8xj1kl3B3829ttW0OdtmK/E0MBWAaESh6otX"
        "aQjt+9dFq7pap1ef4ajq9ac6Us3/HAWDs+yYtzk6H8vXgIdi9PNnArTIpEWrzghTBKsBkR+KgR/wPGMw3fqbnST2vlj53iiu74+gJSvE"
        "P/wuE8fNXu+4J+7vltXHOkZY9yXmrMq3TINEkDCNwaRiJ45bH7nBtlj5MODRY/diWUJ9nOrm13+EG7pUDhMOpRdRMDXx1vbwWsbm+0V5"
        "s1QJNi1dYS9cju+7qvQfeVgSCiGvPVy59fC9+sDYrVSqip3RTO3DMwx+B4kTKi/Dxkd5ExQWB4U6LbZsfKQdCExw+284UQcb9iW9vGJn"
        "dxtwOxqRupaT37ZGSUaYCLIgMq8/YYG0USNYc7okJ/CM39TWbT0H0TBwdv7PKwpj03AWu7Oh2cJTS1fTILQ68ukBy6Kr/1rVC8MEigGe"
        "R2qmT5zelIg5vNYz0c8i09Jd259I40JwHAnq7/HRm7oOirdJ8ChWvt4N+TUoCjMG1oQOXJNYD4ZA3qO3EVT1DQZvt+ukdrbnRpxCdkwr"
        "Tk60/w0cjnMKDdujTVccOWf2ni0z6xXSMU3iVqkwTWDzBYryo7mpRkUFUScjY7XWHjp2562YTbW8sI4B+dIACn4pUFY9czpr1pOFBoiN"
        "+pZwgrHuj0uxIxNwXL/XPPV/QRwPSsB5XTcgubDuQnmcqQiAP0ewAAoTf5c17D3s976NUOw7QA6w/OJfUsyafXh0Eo5L0paGKfd77Bq+"
        "1WTGlKSHZCfELyrhgkAEwe4fFAiEaTCVOwt1M2oPms3TmmD16ul3m7qZy6m7M4N45rxEH2wqGNSBZgjP/bjYyYbt9juSdvrHBPyle8Ut"
        "q1ty7ygYHN9XW7CbY4oL4vTlNUrW1xXckwDvRnEpPlDg0LwhfJWjZtcVezfNTPg5tzTJ/9KF7eflxZ9xFVjzht1xJCK/2cEKCeSDzU9D"
        "yhSXqQsT57eksb9cbWm49kJxtWaeFk9Jgb0BChQ0dD3+xur3948/fZ3qkDWNxpCcp0nqSu7sKhmLhROCyCcHEwNo1xM/d0rV+i/yPHGv"
        "KyObi/IDEPLgRYIlAjToDTZ7BeJ7FVwUBJUfK2YHqfT5Oy5ODM2tCCgfA4XjlISpY1H+rtuF81bYx7i77jhr0jHryS8SDVsSERuRsUFJ"
        "eErOO+2Xr1R6baN1/ve7fqRDFur6T2Gu7Fd9wCKCDPvg9wat6vUVJy/l+E0+c0fxdBMnZ7PeCEomMmrllI566Z+dskk280vg/E7345+2"
        "0deX/hZF9IpZMFNFN3SdZO3WXSTlZcYJmReXhKH4IJwgTpaOllaOZF+g9Fynmzxvt0jwsbz5OxBRZ7yUjhfayB7YX12htfkvK+OcFwnp"
        "QaIcgSrp9U5OsSCncE/bl38SxfSUyTdWfOM1YhCVTgEHknEoOUWOFvvrtNdXsguXJ92Zsjklc47k5D8fsXlCGgtAIIDGa3qPtN42MSSW"
        "1pN/OBrYmeU6L6yp9eKZIsKjYF7tKQv1R0s2Zxo2Rb4FWArWard5bT4FO50kNokCcl9pMsm7Z+2IOmTa5idjCEl6PayT/4drScOWN6zZ"
        "La3M17lZcJ/z/qF6Uh/hhdrH4/rbufZ0gOQPosKOFF7wUb+dT5di3bRNnJFgGrG9eAKRZw4jIsY34J6p02JcK08E5FdPO/r3x5SO6Q8F"
        "jWFvCuQ7YhTf77J5+UohozHLk4qQio6InfhrN28KoyPEwQcD3PxN+zldP7jb+mzXVkjDPrR0x8JCc1tRLU6yvV/dXnVe3zVN1+OB5OzW"
        "o/MuBR8I50thMpOEEv2xTpTX8/s1AG++os6lD3Oq5stXfrfnHFwhYs0vnoJfoQevtShorExaFesqrdR2mV3I0iGI6FCYDmNhZAs/Lo2f"
        "4qDbU/Zha8kD3ei2tdkO1HqB7/Hynvf4IiRdud/OsRFY06Vq5NKxXu7enazgz+3DpSNOmOy4OV/nH+oAoUmrij8A3XrfiSadw6XC01B3"
        "6caOsL87J/VISXWbp4+rOWveSOdquLOzcKK8lf+0X7zzsCUr0bcvobdtS5BpjT3ffnCTYYRNJFEE5vTmjrp/ypoLvjq7y+3cc+vxPdUP"
        "gO9wifALJlHsjbbGnYty7c1HGTY1Lo3JoX+c5Wu2MyFk8FgLloH1p4JmOW/gyMjTzi1opJnJFu8kRfMV/PceAcEzc7GQr/f3quacc1sX"
        "ynI+rNyE8mZ5BkgBB59VBcyNi6LZZafTZ1BPZNk2N3kvl7xqJTOi+UA5G+p41riFHIs7UpX5NCo68lp4hsrRa8Z8BZZu6MDd7QfQfMEx"
        "bzqPBD315Yn9W5lJjyVdGiKAhFZZwhgonHPjm1bX77RIu2s2fMnLqHSy9gSnBW9ESQIDt0AA9AKl8xK1vRXhu8e+pbeK2aveaZLjKWEK"
        "CxSpg98qfOiTn5m/aDnQa0bXSHgjFZt7iWeOAr5D0wVEFpgYR7kSMmU9dC+aH76bVjPujtrLwnLUcxWHD+O/Y8O+NEh0l1fs6DwaEfjS"
        "RkYHBatvgT8nOpurDVMOvPEOHKPRRoL07FsyX7Rjp6EvyE4hSzzvPc8vYo8KwtkAt7VbQX2Fg48Zex4c+0FNo25ZW/F6GIcKosCv5eC5"
        "dDmOKpfESa3bS8y7u6y0+/Ch8ejU30eJxtiFLV2pFh+yMsnh9PjZJx1iL+qwd49Bw1liiUtMa2o043C1RE/06/EaRTrJ4r6/TRJ1S1e+"
        "sKbno5G595faZS2LWnNt+s0dhsEGXpeIvghA9xPSRhmzDkxeOf+1zq6sHG/PiYSt/gzbkbUC3rCwmxcbidgMiCEEez5T2bqqM2L38o83"
        "lvZ3axZVhH5g4cB+pd9mFbGdoTXalgsBttrnrPym6Dv1ZSOLEGyMYAxuEYAdBzL2J6Gvh5n8r83fzqGvVZnd2eLAMqh3s2saEYTNBGNM"
        "YnU0v0lWayulQsqK9NZxJBae3+QWNgYKt23WyP7k1QvUUXIUI9Pt9+YuyLIemTT4Yj5GkWurfKiuONODWMA4Z7iri9KlnqkZ959ooqnj"
        "J94S/r5uxgnC7BKLtotHT1oYKMWPDcRZa+G0I6at+U4G4VXvrrhLLXDN9W61/y8wUefK/xXL2SSx53UGu+W7V7KTjuZE/6X4PJAOMbCs"
        "EiKYRr1MjbYR19PefEgMzcsRy9ZesWoYYWj/BK+98sLFTgrph0oszFVci5oPWrjDrTzV0IgjchVnWH641Wisk9iiWR4sr1FR0rhfi3ea"
        "UZDkN/S/DRIMI1gRB0atV4Dt+CUEAlxi6pH9NLfPDmSun3FudBLOXnTaSpwpdAa2P99Aj1jZlvdgCSqVJggabMiIw/+PomTz7t35zfvi"
        "N0W/At402Iderj57ebhOuEF6vpdT2bknyPyfoCUrDDy/6ZgQc+ZzNSyYBHgzKQAvUvv0ygOmgKGR7jeinjG/b2A+kCXwpuQAGPEnYvce"
        "OnRBQzTmwBSDF6gr/3Y/MDSZT34cWFTcEH28fXo7c8GoIJw4nfb4kHxSzcj2tSvjxpWpbWbj7i/2/D/lpig1"
    ),
}


# ── 575ed15e, by bytes ────────────────────────────────────────────────────────


def test_575ed15e_is_the_canonical_pin():
    # SCE-REPIN: 575ed15e was the canonical pin until the move to 88f6f96c; it is now a historical
    # replay overriding exactly binding_catalog.yaml (test_authority_pin_move_v3_55 asserts the
    # current pin).
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN]) == _PRIOR_PIN_OVERRIDES
    assert _PIN in _PIN_GIT_OBJECTS
    assert _PIN not in _CANONICAL_GIT_OBJECTS


def test_every_pinned_catalog_is_the_blob_575ed15e_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == set(_REPLAY_PINNED)
    for name, (_, blob_sha, semantic_digest) in pins.items():
        _, raw = _catalog_bytes(name, blob_sha)
        assert at_pin[name] == blob_sha, name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name


def test_575ed15e_overwrites_no_consumed_catalog_of_95015fcb():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_47_GIT_OBJECTS, _PRIOR)
    assert {name: at_prior[name] for name in _REPLAY_PINNED} == {
        name: at_pin[name] for name in _REPLAY_PINNED
    }


def test_the_self_host_lock_relabelled_at_575ed15e_resolves_every_consumed_catalog():
    lock = _replay_lock(_PIN)
    sources = lock["authority"]["current_global_sources"]
    for name, (_, blob_sha, semantic_digest) in _catalog_pins_for_revision(
        _PIN
    ).items():
        assert sources[name]["source_revision"] == _PIN, name
        assert sources[name]["blob_sha"] == blob_sha, name
        assert sources[name]["semantic_digest"] == semantic_digest, name
        assert _pinned_catalog(lock, Path("."), name) is not None, name
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION


def test_a_derived_lock_is_generated_at_the_current_pin_never_at_575ed15e(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert (
        lock["authority"]["baseline_revision"] == _CANONICAL_AUTHORITY_REVISION != _PIN
    )
    assert _lock_source_revision(lock) == _CANONICAL_AUTHORITY_REVISION


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_current_pin_and_575ed15e_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PIN
    assert _lock_source_revision(lock) is None


def test_a_derived_lock_with_one_catalog_at_575ed15e_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "binding_catalog.yaml"
        ].update(source_revision=_PIN),
    )
    assert "source_revision:binding_catalog.yaml" in _lock_failures(args)


@pytest.mark.parametrize("stale", [_PIN, _PRIOR, _ACBD, _DCD9])
def test_a_stale_revision_is_refused_as_the_authority_to_derive_a_lock_at(
    tmp_path, stale
):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=stale,
            lock_path=args["authority_lock_path"],
        )


def test_an_unknown_revision_has_no_pins():
    assert _catalog_pins_for_revision("f" * 40) is None


# ── the replays ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("revision", [_PIN, _PRIOR, _ACBD])
def test_a_prior_pin_replays_with_exactly_the_575ed15e_binding_catalog(revision):
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[revision]
    assert set(overrides) == _PRIOR_PIN_OVERRIDES
    _, blob_sha, semantic_digest = overrides["binding_catalog.yaml"]
    raw = (_575_REPLAY / "binding_catalog.yaml").read_bytes()
    assert _git_blob_sha(raw) == blob_sha
    assert _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)["binding_catalog.yaml"] == blob_sha
    assert blob_sha != _CANONICAL_CATALOG_PINS["binding_catalog.yaml"][1]
    assert (
        digest(load_document_bytes("binding_catalog.yaml", raw).document)
        == semantic_digest
    )
    assert {p.name for p in _575_REPLAY.iterdir()} == {"binding_catalog.yaml"}
    if revision != _PIN:
        # 95015fcb and acbd296b share 575ed15e's preserved bytes; they carry no replay files.
        assert not (_REPLAY_ROOT / revision[:8]).exists()


@pytest.mark.parametrize("revision", [_PIN, _PRIOR, _ACBD])
def test_a_lock_coherent_at_a_prior_pin_resolves_as_a_historical_replay_not_current(
    revision,
):
    lock = _replay_lock(revision)
    assert _lock_source_revision(lock) == revision != _CANONICAL_AUTHORITY_REVISION
    for name in _REPLAY_PINNED:
        assert _pinned_catalog(lock, Path("."), name) is not None, name


@pytest.mark.parametrize("revision", [_PIN, _PRIOR, _ACBD])
def test_a_prior_pin_lock_carrying_the_current_binding_catalog_is_refused(revision):
    # Never mixed: the relabelled lock with the current (88f6f96c) binding_catalog bytes does not
    # resolve that catalog under a historical revision.
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    for source in lock["authority"]["current_global_sources"].values():
        if "source_revision" in source:
            source["source_revision"] = revision
    assert _pinned_catalog(lock, Path("."), "binding_catalog.yaml") is None


def test_the_dcd9d009_replay_is_unchanged():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _CANONICAL_AUTHORITY_REVISION)
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_DCD9]
    assert set(overrides) == {
        "binding_catalog.yaml",
        "product_topology.schema.yaml",
        "repository_registry.yaml",
        "technology_capabilities.yaml",
        "authority_model.yaml",
        "product_kinds.yaml",
    }
    for name, (_, blob_sha, semantic_digest) in overrides.items():
        raw = (_REPLAY_ROOT / "dcd9d009" / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha != at_pin[name], name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name
