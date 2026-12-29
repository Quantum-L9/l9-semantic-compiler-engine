"""The canonical Quantum-L9/.github pin moved 218057b0 (v3.62.0) -> 1a98aa83 (v3.63.0), docs/adr/0021.

1a98aa83 is .github main at #461, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.63.0 (docs/semantic-foundation/v3.63.0/admission-decision.json: decision ``admit``, candidate
2eaac7b3, owner record issue comment 8077498683); its semantics/ tree is the signed tree df4fd546. The move is
proven offline, from the real git objects of both revisions, as the earlier moves are.

* the revision: every catalog it pinned is the blob 1a98aa83 names, found in exactly one vendored copy; a lock
  coherent at it resolves as a historical replay. The pin has since moved on to bd9cf664 (v3.64.0,
  tests/test_authority_pin_move_v3_64.py), which changes six of them; 1a98aa83 keeps its bytes of those under
  authority/replay/1a98aa83/, except two whose bytes date from dcd9d009 and are kept there. Mixed and stale revisions are refused.
* the delta: of the catalogs 218057b0 pinned, three change, and none of them changes what an existing
  product compiled from: the binding catalog and the registry only gain entries.
* the first pins: three contracts no earlier revision resolves. What they open is proven in
  tests/test_admitted_behavior_route.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import (
    _catalog_bytes,
    _object,
    _replay_lock,
    _semantics_blobs,
    _tree,
)
from test_authority_pin_move_v3_62 import (
    _BUNDLE,
    _FIRST_PINNED_BY_ADR_0021,
    _V3_63_OVERRIDES,
    _WORKFLOW_BINDINGS,
    _WORKFLOW_SPEC,
    _WORKFLOW_SPEC_COPIES,
)
from test_authority_pin_move_v3_62 import _PIN as _PRIOR
from test_authority_pin_move_v3_62 import _PIN_GIT_OBJECTS as _V3_62_GIT_OBJECTS
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes.implementation import (
    NAMED_ONLY_RULE,
    binding_generates_behavior,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _REPLAY_UNPINNED_CATALOGS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "1a98aa83a5c71492ea8a5746ebea63de0495783b"
_LATER = {
    "bd9cf6641f8cd11837c5abce220381539e862227",
    "6f4ab2cfd6956353335612ba3ede6789233ff58d",
}
_SIGNED_SEMANTICS_TREE = "df4fd546b830fc64f8b89f1ff216be401998ed04"
_V3_64_OVERRIDES = {
    "authority_model.yaml",
    "binding_catalog.yaml",
    "compilation_profiles.yaml",
    "product_kinds.yaml",
    "product_topology.schema.yaml",
    "technology_capabilities.yaml",
}
_KEPT_BY_DCD9D009 = {"authority_model.yaml", "product_kinds.yaml"}
_FIRST_PINNED_BY_ADR_0022 = {"service_archetypes.yaml", "website_archetypes.yaml"}
_FIRST_PINNED_BY_ADR_0026 = {"implementation_ir_v4.schema.yaml"}
_REPLAYED = Path("authority/replay/218057b0")
_ADDED_BINDINGS = {
    "l9.binding/json-schema-2020-12@2",
    "l9.binding/python-behavior@1",
    "l9.binding/python-dependency-package@2",
    "l9.binding/python-gate-node@2",
}

# The exact 1a98aa83 commit, root tree and semantics/ tree objects test_product carried until the move to
# bd9cf664 (byte-identical, moved here).
_PIN_GIT_OBJECTS = {
    "1a98aa83a5c71492ea8a5746ebea63de0495783b": (
        "eNp9VEmzo0YMzplf0VU5Ou+x05CapILZjG0wYPth+9Y0DQazmc3gXx9mapJTKjpIKkmfVCotuC7LrAcsB8Vf+pYQwGMphhGKEizw0SKZSJDjRFQUBS"
        "kcTwgrcKySRJBqUEuqHsQsRoREsqxwskAUBqIoZqCMJEmKGY4wjCIhnLD8v/FEhrEsR1CEEZcoCpuIEeERyysih+MYYoIgjGRMoaG/1y2w04WtyVxk"
        "FfjGs1AQoCKucDs3fT3FdfrX0JG2+6zqljTF/Jlm/X2IPnFd/glYqMgcL0u8BFbMQhT+0WxPWmBl/WaIwLefsL/+F5Y2aZel4OM7rQ3LdoFneeBoW6"
        "56OgfGDzsFKPDqTLxW1bWmqv7a37b70eq0QGORD4dBPN8LVVVrCfuq3dguRnWRSW0kWbm0O4iMviYU2HJvPTK4oGRmVWku2uiqN8kwutu6jsK50sM1"
        "F4hiiQnrnF/pa+BV+dQ7l+NY2dMMn3sKHG+ueGsfxtYcd5r7nu6xpulYn+lQiL/kmhtXjviEDKq87srah7HjbTtvx+tmo9xtq8ooQA6XI3eShM7cNz"
        "XRLrlQMqZwy2ghdEo9nL+MR18ckup9QPQ+sItc2ag3N+DSIG46fxkcoPH24t3oKt5++ff9jqDnVkzcmBFfT52ld09Npp3wiHaB38FdfsPkWqawHAz8"
        "Xr1noRcp4NPh+Xzf3YtjYHXWK49XGUF4q2/jMsaW5daXGfvFdY8mr3n3HB+tZk3qiSFP9iN3ZJ8CDvNl2dt+8Luyho9bY4Sm7jDVsJL4lakIOeRi55"
        "TnSPfOrjEZ++y1aZI5HdXMmQPGYCjAqSrrZUJpev35SK/7Tf5kuorX5EAxq6vW2FALH8dOvD3crVmeMRbt2RvG1D6d98/ZSSmQ0Ox5VYdX+eRWQSSd"
        "WD2cmJF7H3r0VWuey570TrcvtxQfrHmG6kk6bnV+7T7H4hUGvkSBXJjusonfT/a4rD2fNfn7EBeMBrcazI5OOp2YkHYV/+p92bDiGNxeJaHtu3F/H0"
        "3WdykwSSatM9LO2BjNfT3crvaD5cjkyfe5vYRmpFlvnquP2kayLjZMq+IkpJ5WXC2bPiNDKJZp7nd+lIjZ1K/fgmVM5XQaKfCHPZMl/Y/dN1z9vy+C"
        "ckibEtAMRQFa8hxI14NfBYkFSVuXwB9Q1Q/lx16hUbq8BhoXaIjJB65jQidVvChlkxWk/WApqiUFQR35HaD4+78y66GKUZ/VFRj5T4n/ZH4D/Z2Afy"
        "DgZ3wH6mQpKS7uhbMAVfF3hQNo8VQEdEOUE9xTfwPdbpNr"
    ),
    "3c6d7babfc43bbab0b48df5999a923ee14219fb7": (
        "eNo9031ME2ccB/CroZZAMsYGKpuKmf8wS0uLpR1EGdAWqEBb+gJ22bi112t3cO3VuytY2R8bAongGxvGDnEEIo4NhrgqMMZwoGZsEV82cRDY1FGBDX"
        "mxrI5UhF3tdffv88n3+T6/5x4Sh+EdfH4yDxDwqG8HF0L1diMMLAg0Hwq/cRRLzqxDW1PhR08n2F18Hk8oEFAEM8K43mBASK5Db0EBTtLhvmIs9JJo"
        "ehQM0zpmxhznJug0M0J+YDcA3Y25UI216Nutnd+Zs5OueLk/J14LplEEMVsxHAb+FugK6hhMi6gdwlv2ZIWGPtLP0jloMrATavJ4DEONCxLHgc5dxR"
        "ef3/hlkl4tJfyVAK51QvVZpdvbBruPzxuGvMvZj93BXfxFUcRKNaYKD967nSvIZw52bf5Iab5V9Om0OquXhulZUrlGzbUYAcztXnw3NfLZYEd31Jay"
        "lLVaS30UjcQKiRRUZIJihVyiFWv8Oi3e+3Fh/1li9dfv0Wif6KXIKhH2v5ZrVLIMrUYmz/LTU2Mx7rHhGxXSt7Z1ChpsRRdyNs4EDpKbDKoLQDU1Dj"
        "0KFsA4gWBW2Aiq7RAEEwSGg0ocMyEoTIClAjCRlyjk8PkcPg+I3H+55iJXW7eAbSn7gpf66qkf5L/Tm+fKxFK5WgoYMpxE3r/A3sY9++Ierk39Ve85"
        "HTxNnr4E9qcCS5/0zR4xpzBHnjbrbRW7YPbkSQ9tVNJ0SZ7U3x5xxp57eWSulVW+8b0mx3FWgzM8JIhgG8a1lABre6U3G1wRr5t943G1PQmp23W9aT"
        "RRS8ValUyj8ye1MuYzFGdrSi/bm9OPvbZ7w3nhreEg0yqVCtWLwWoiizZUSbBn7cyFBKHI4uuP6G+llUYhUfhJ6bavOycO/6lri38DzTs/a10aqDsR"
        "GKgRgwgg8oSqLeIVxc7y983K7rkvk9KO3dlOJ6CohUseJIEl8sLjQtzHGZbE3FlJvpZT2y58EkjAbATA+pFXg+6LuQeyDl0dqYj2LQ53ugKrNgxFIA"
        "QmAMsDDtsV9+aVM31ltpNECuvB4nJPgODUUHCSAKpx1j+3d9ct+TqOHO29VHVdE1bbQrfA7SYTl8SoH/N+LVuzqT1nc2W+rKNa/fBABMJ8h46xU9cO"
        "UznO1j+wqHhdwhPrISU6Ux5aUXn3pwAhIByxUeI3ANO6lp0m5wCDfVR2PX9d1+ylBWzRW0mEmsl9xWhmL2/VuNLbFOvZNJAW45wPCRqSRKxmAlB5C+"
        "dHn6+Ps9uWYxkmcf1UbEM6TUhcT8JmB2Cqvns1e4jBLFLu106+7QoblFaHBwgJW2wohQggZNrQU5x5erVrMWV8KsbYk6RsMdDnLsPwEhOKlXGodwnj"
        "Jj0Ec3DYjFDxjhfP9Ktp9pxMclCk6o++2bTyeXiji1H/H7fH3BQ="
    ),
    "df4fd546b830fc64f8b89f1ff216be401998ed04": (
        "eNqVmXkgVO0Xx9VrCWUpu7IMEkIxUfRLKioUUipiumYubmZz584wtlKJSshWoZSEFG3kFZKyVKpXESnUW9q1IEtR/a5lNDNcvH+m8/3c85znPOc55x"
        "kEBkG1JQuMFwosXLDABI9XA4gIDSbAoBfEQGC2ARugkAWcfEOtT1xMa/wyXTP84aWNcJqJtD3H3NMTJCIgiYBaAwiqIhKIZBqDCYMGDKI3SAGGCM+/"
        "rCrF798nu3dvinxuXGV49xf6Og4BJnpDCApBNQQPGAR8CAjIQAhEGoVOY0AIRKPyoKiVc0RviRxTqX6XbiP2ZEZOTshC4gQoOkzbgf6Vn5QSIlud5l"
        "FuvKLPIGbbo23fZb+oyoxFgqgISCZDXiCVCGK6pVPUmny8/s1a8dQv7q2WT0WJM3bETgjDcCxTpm7VLFG9zvVTfscJr/db1X6O9WQsFh1AEBCmMoZU"
        "eEdb5BspX934gf6WW3i5s6WJQW5jqWAmGRyWRB16poEPm31tyvL5j441LCt39CQljEgQyBNNBoI3CJBAmEChkUDykEr1UTnLXDTgQFes/BTV5rIdFR"
        "WCQfwqLvPoqinRuMhT2o+vGPqtNw5WtwYWdnPMmSRoIN1Af5DIHAgDVkS0diT21yAx3axp8sdYQltC/Ros6ifBILCMeDAz7P71N3m6EDyS0c7SCJyW"
        "bnhW32sEg3jTYAhhc7t+0Thk/8zVM1i5pMzqmpIEpsbensuj7GGQQSMPfRkrOT6qyB7Ml62XUFzQancqYdVuw7x2ufE4GFEwn/PbyHTp/hcB3vBfwg"
        "qLxeNSa3F/MDQqjcLGdGGqnkNk/8qpXX9P2xg4Ty7vXWpHpyC/FuOz/eEELfMol5jleRHxe6wX+loJlhYOSz1Ab4AFodEn0qhoASAiPEJLu0Uvp2+F"
        "9uxKfRuln9T53tjJzpYjhKgkiOpFIAIIQKZ5DdnfaZnpivOxuRZ7VL9fJr5m1RVSCzBsTwSoNCpEBMgEBo0JEzkJnHlXCba/NP3Unvbj2jNhXdrmFk"
        "bCiIIOeEBkNBIcY2kBB93PoPb7h3I/lFPe+wk1de68wm/MvQ1DKvE4tb7IJxW7jSLNfD9nLVjY0aRUwFHRBtcAoIcZmUQOd4if2WG9yarDzTM19IR0"
        "pc9msV8jIAodIgMctSc0ckI1D+pVRXdDUwl2hY0Vin937I64t4dHBHLFflDhcGC6KeVEmHjc2sKCK9amli+rKgL5FXSAweB8wdVmwwVDXeeoU18SVz"
        "1KuSamgq/G8dvDIBGE6Lybq97vuJ2pC+j3z0+z2RgSkumlwfzIpaMx0EsBIxJ2QKLNmV4HtQ3uvw6LR1HtJXpuZvNIB9OXAFK9ICrIt7zEk631ATNu"
        "JkldDSp1b9EJeX2aEjSGljeKq8Wm1Av/sLmwt9ZiK8WPrLMqOYYwIqJ60mAKMFCOIZjHzXWbF0uo/SxXsPajV1D6Vhp8wLVsGUPFVS+6tZyKHGeu/m"
        "mn6xZoEXgiluo2I+SPYnAVwx5Vy0m8NrE1UgeXdRym7QhLfDln23qOJRNmoCfKi8ZCa/vgF2h0EL1cB1KNTgbQiLCMsCJ7tFiivjnibc65qyKC2sYa"
        "+6cK3vGcPNYYCwvp17nOLfhLscqrPrhe61crSzfv6jCWBNJBKgm9zdiEgVsGRNh0TtQj+jadUduXcVw6d0pc5nn5zT65lWUjKhhijZXvOxe19TXHKp"
        "eGBv4wct9R99XO/LwsR0OjABCVwHOXYVU7fMeBTTEKjoszas+EKGj+SrOhGB0eB4Ox7Ng3ObhPlQ7goVitPG2AGpGyfN0ZXgp3kSGMhGLgH1ieMZhO"
        "v1pthcJb1r7Xje//K2DlGsGPk2ViuNnnEf9441urJ3E2YYv7k3PW5ZmchviQNCqDSUEP8nDZHQ72dNzUfkbJMWupJLKIXc7l02CwypFRwqGsJXBnPN"
        "baHhRlutwruTJPAW/2oWd3i/2x/ddk/yOP/8YuerB2e/TdJ/5x2ykUeQtdbfVo1bmTQWKEyl2n6Z8rItIrAnbZrjBp+kfdHxBx+m84fgcb96c8L7Sw"
        "qAKcjoSlbQjJ++ogK8ZLBFkQidPtsUDquBGsSy/N8T/jLdO243skshvUy/tdKD0xDWOxOxtbjd3UNFTm7qqNeHrQpOTaO9MnvDCuYoDlkaLBY9vXpQ"
        "LWrzT1tbJJ1AzHjseimBAMRwJ+fffUlNkEJZoluV6Xu9ELeTfO4mUMrAkZuH3RjhaGPMbvpijKm+e+8cWldXXkhp2Cg5WuH0+2nAQOwznpRt8YgzUJ"
        "5wzfs8XmvYA7lYTKy3hpXJvPVev/WZimW1IQdTIiTm3DoaO33wiY1Ury6hiQFxUgY5cCOYUz6dnzHi+bC5spb9uLn6/xMz9ubAKG63dbZf4XEOJK9r"
        "ug4QQcL264WBlvwAcYmcpYAJmJvctzLF0tw9+Ezeo/SPIzafcpvc7Six6fhOGSqInOiXvfLRq767JiSzOCziclLi8dBoEwjN4/COA/2GwOmfcy6iMN"
        "F6mJmL54+sOsQXs1ZU9WAMeck+iDvQqDMtBjYbkfHyel02EZnLLTJ9bvskahU3avcPg4GAzf1xuzW2OvF8RrSc4pdW4ouCsE3okapnhC/kPTG2+HgB"
        "jemNW3VTvp98KyFJ/8i74XJAWfjVLwV4zmFe0qIkUzs8pqe9NekAolM2QO3xkWoY0kejESCSONF1p9IE90hB1Szo+NNWt2dvJMk0k0s8LJl+Ne1+zk"
        "KMk0D4AMBQzdqZMI2YFfU9NvUKyzlagM4UUqxJ7jXT2lE7Ew4hbxODLZj3oj+UvXtHqf5W6pd3syzw+jvAGYNHj7oNkDDXqDjr/+2F4FlgRAlUevsw"
        "Pk+31sViTvyq32q5wAheGUkIFNSV5oVfGiNZaxGx2Dz+p3znv8h0RFl0RgMGF0VuV9qLiS7p0nW1a0ZXHejzvexEPGylpPaWPL+Le1P3T3knx3m0U2"
        "2irNtySDpPfdPfrvsPJPOUJjCY9y9UejWq1z9cn8HG+pM7dnpb8MyXHRHEPJhMct1KJRz33On9gqntXuv6Rr47HPO+jOZZOi8C9kqba8xq5NwvXbQ4"
        "lyVvOTsi6t3I1ggzDCLyUaIyoXwb5I/n6Drt/cYZzkaXJrMhB+Z9xljxWbiR88UFut5nLZdH5OS1JGAD+Hqyi7v5WYVZBTvO9r+7/JAppypJtrujl9"
        "H0Shk8GBNB5Ka76TzP6m9KrwfPHqlNszXU5kLRCWOvwPG0vI7yOwJTqrYaZhf8OpiKyiZ00irU1HPbC1xrxZc5Hspu2X+vDy5vvtVgc3dpR6xORytF"
        "QWAEMAlTMyJLRV6esQyp6QftrMtTDMtVtWV+/OMYV5B+m/+wxuduc+827aa6DocO3w99YqFqdxJQN+/GuH3ipUXZOs3np0ikikXcLMUzE/+mI41mj1"
        "IbKJZHD4ITCLtGdecNQhg6/eYjqQsPuDBklOjlPRTRg1AZTV5OFuFdwLef9AOaUf36L46ZiW77A9HSD6gAiv28UXPZWr8ujTWLfMk1WTDMJ8r4twxj"
        "Q6DeYzvkn7LqMU61iT6pdXq3Tk708nOmc/4DameZAhrzH3+n2o2fMX0plN2W4UmFiSIJB6eQ9n4qXDhMH3JMxTdvr3bK3A3sVne7ZDcyx3lQUvKzYy"
        "59diHIn36zseXdByPK3hel9Yr+3IovzAg3tHpDQSk4gQfND2nDMIeTcCr78hdmUPch4tkaz5YRkSuYbPeuRy4P4KPXCDcUFTTcq6OEdR2a9X2cUsHJ"
        "5Ph9DoNDSMbB5dSVWvkPsmnWSL21/MHt80oKxyOJn+R8c5nZz3PR7p2gMWNk2AQ4+Crn2ns8Td29mBXzpGS8ec5tnxC74tOdQJQjPWXf8I9Gr+IOh3"
        "jZbyjohHltY/81ygZ/UuoRvvk7/WJsqUyHkAHn6n4E2Uhne76y2iKoyUX5i+tWK/O3p13QtwxH5wk2kwm0Akc72JtHY2/FvRWvDNbqPEzn3lD+8qfA"
        "S8Rkt4H8l93n4Xwe9jMbw9CywznN9Ifk5wDhytYdBBIk/w/t4yRSJhbT/j83FQd6HyzRMfbaTbRmS+TAgeLB/cNc75VMA8u80hYpLUc0ubqIbi13cS"
        "Y0YUI0+IXIJnRgJB3+6FK+Scc9q0i2UXLfcS4Ty3MEAyOPjgz2U+vySGXZGeoUpJzTZvfemxWviaqdiY5gN1cKh7dHAKOhqf8CjraVRMRNHeTPkjRf"
        "NHFGiWIgMtjTdA9QInbABckzSVVyf/2s5MeShs3xgGJLWJ4ydAYRw3r9MNv2yXq/fo0fLddcuk1EVsl77mJ3E9XnAFYEEEFe8XtqPQuT3xg+D6n0LB"
        "XnTOqy8aXhbIV2y7qz3pUs+MWj4c7DOkz0l6PS0uN59jjgBeQ5MaROKavse577LEXTUuGUXfOV035bbi8+JKxG1dyAhs5BcWmhcV4t/lNcFdR8L8n5"
        "uJ4RCwthz8Pd3OSHGUcuDXh4HTN954lXG+XKxdPU4JaSHZBq10u9ucV8IeF4SxAU4btoNa0pEPGfvuH/1JOU3ZtqH61SgOBUSAP8vBculqPEUiJSSt"
        "IZxw5Y5VWW/0oamIzORR/DG2Z4vWKCYGrU2xTp+qd9I67hKOvWcCGsYSS+1j29JiGNG1Qt9jXk2dU4I7Lug1aRK/WxqSxXXfP+kaebTXW31Y3pZr9s"
        "vIehRs4KWO4AUDdG8ebdR81kGptUte4UKzczzcpuO3+zDMx9ZyecNCL2x0vGQzIAbvgKItt/hRV9ie1Z9urvrVq1JSvesjCwP2J/1c5AV27qpTN1kG"
        "sBW/ZOe9jLn9pGJsEYyOZIzBLQLQ40BC/4vn67v1//fVx8K6v02O3fXBmjX3iZPFyzFB6Kg0wVTbQPWeYbqhZlpQRYnmphChZRe2Ou2ePIp/fy4Y3Q"
        "i4t3xZXQe7WuNiTm9lweN6jwlomLPJnPOf3fuABnLOrIgMy/DcpdmLJ03idyuc+sreP1par9PS123bNzzwqG7dirFhg7+3TFB/v9Y8UJ6l7UooYJzT"
        "Ce0h9yhnqcT/Jxq/e96CH/a+b1BNxeuVGn+9dOSk8VzZxImBGIErVkowaMuznbv30dvCjdOWOuZ6tFn+Fxi/c5XvBHK2Cu17lcn+8MP9uC1OZbrPKm"
        "weSIcYaMLzEAyinqfFmAlqqrscEkCu5AicV1+zbhRhaAu5b+TK4hW20hmHSo2N5B1LWiONN9La/qiYA4/SAJnAdf8z+HtYUplCQoTZVslSrwar0KJk"
        "e4l5/mocwvB8ytueZJp8LG+aj0v+oFIZKDmnurTpgBqnVCEg0XvotzUijQajNxQwbjEGzKeuxONppQau55/m9luATGfVc+OTMHazy1zoTLEd4Nu8mR"
        "629uuV+yuRaafHB7GMML1a+TR3ia+L8+wtbAarqDIlqp3+z6UJYVgPQfelDJ/2meoz7iFSrzbvt0zsXeAzAcsY07EWsqeqRePSMJ82HLTlJO65qN3r"
        "lglhGI7lA8m2xsbbtpo0X1Aqr68MXOYUB3KzBtt6wuhfPgWuis0+5v+tUaTr8gwcQZcVHNlSM1rH22Y3h4fUdO0LMPo3YOWauW7dOH1CzpJhDYtGBD"
        "yYZICTWy5LtjpkromjPt2gs+VG0idYKGebxLCpHw32IaBtEDLUr0FU5sDEjhWrwne993X0l5Ae+pdcb4w51jG7g7l0XBBGnNJdPx4/qahr/sqRcbNQ"
        "5qvhlHsr3Lg4nmSaHxolMpFJZg6v1k4VckmX9vTN2x/Y7xJ6VkqVirfnV4zq3VvCPuZs8N8X17dSTfjxQYmlh8+61f8f304ogw=="
    ),
}


def _loaded(root: Path, name: str) -> dict:
    return load_document_bytes(name, (root / name).read_bytes()).document


def _at_pin(name: str) -> dict:
    """Catalog *name* as 1a98aa83 pinned it: its replay copy, or the current one when unchanged."""
    _, blob_sha, _ = _catalog_pins_for_revision(_PIN)[name]
    return load_document_bytes(name, _catalog_bytes(name, blob_sha)[1]).document


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_1a98aa83_is_a_historical_replay_of_exactly_the_catalogs_v3_64_changed():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert _PIN not in _CANONICAL_GIT_OBJECTS
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN]) == _V3_64_OVERRIDES
    kept = Path("authority/replay") / _PIN[:8]
    assert {p.name for p in kept.iterdir()} == _V3_64_OVERRIDES - _KEPT_BY_DCD9D009


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_PIN_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_PIN_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_catalog_1a98aa83_pinned_is_the_blob_1a98aa83_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == (
        set(_CANONICAL_CATALOG_PINS)
        - _FIRST_PINNED_BY_ADR_0022
        - _FIRST_PINNED_BY_ADR_0026
    )
    for name, (artifact, blob_sha, semantic) in pins.items():
        document = _at_pin(name)
        assert blob_sha == at_pin[name], name
        assert (digest(document), document["artifact_id"]) == (semantic, artifact), name
        assert document["canonical"] is True, name


def test_a_lock_coherent_at_1a98aa83_resolves_as_a_historical_replay_not_current():
    lock = _replay_lock(_PIN)
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION
    for name in _catalog_pins_for_revision(_PIN):
        assert _pinned_catalog(lock, Path("."), name) is not None, name


def test_the_prior_pin_is_refused_as_the_authority_to_derive_a_lock_at(tmp_path):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_PRIOR,
            lock_path=args["authority_lock_path"],
        )


def test_a_lock_mixing_the_new_pin_and_the_prior_one_has_no_revision():
    lock = _self_host_lock()
    sources = lock["authority"]["current_global_sources"]
    sources["product_kinds.yaml"]["source_revision"] = _PRIOR
    assert _lock_source_revision(lock) is None


# ── the 218057b0 -> 1a98aa83 delta ───────────────────────────────────────────


def test_1a98aa83_changes_exactly_three_of_the_catalogs_218057b0_pinned():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_62_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR) or ())
    changed = {name for name in carried if at_pin[name] != at_prior[name]}
    assert changed == _V3_63_OVERRIDES
    # The first pins did not exist before.
    assert _FIRST_PINNED_BY_ADR_0021.isdisjoint(at_prior)


def test_the_binding_catalog_only_gains_bindings():
    prior, current = (
        {b["id"]: b for b in catalog["bindings"]}
        for catalog in (
            _loaded(_REPLAYED, "binding_catalog.yaml"),
            _at_pin("binding_catalog.yaml"),
        )
    )
    assert set(current) - set(prior) == _ADDED_BINDINGS
    assert {i: current[i] for i in prior} == prior
    # A binding that generates behavior is never the implied choice of a product.
    for entry in current.values():
        if binding_generates_behavior(entry):
            assert NAMED_ONLY_RULE in entry["rules"], entry["id"]


def test_the_registry_only_gains_repositories():
    name = "repository_registry.yaml"
    prior, current = (
        {entry["id"]: entry for entry in catalog["repositories"]}
        for catalog in (_loaded(_REPLAYED, name), _at_pin(name))
    )
    assert set(current) - set(prior) == {"l9-feedback-gateway", "l9-command-center"}
    assert {i: current[i] for i in prior} == prior


def test_no_replay_revision_resolves_a_contract_first_pinned_here():
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        if revision in _LATER:
            continue
        if revision == _PIN:
            assert unpinned == _FIRST_PINNED_BY_ADR_0022 | _FIRST_PINNED_BY_ADR_0026
            continue
        assert _FIRST_PINNED_BY_ADR_0021 <= unpinned, revision
        pins = _catalog_pins_for_revision(revision) or {}
        assert _FIRST_PINNED_BY_ADR_0021.isdisjoint(pins), revision


# ── what the move leaves alone ───────────────────────────────────────────────


def test_both_workflow_spec_copies_are_still_the_admitted_bytes():
    blob = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)[_WORKFLOW_SPEC]
    assert blob == _semantics_blobs(_V3_62_GIT_OBJECTS, _PRIOR)[_WORKFLOW_SPEC]
    for path in _WORKFLOW_SPEC_COPIES:
        assert _git_blob_sha(path.read_bytes()) == blob, path


def test_the_workflow_bindings_are_still_assumed_and_not_admitted():
    entries = _at_pin("binding_catalog.yaml")["bindings"]
    assert {b["id"] for b in entries}.isdisjoint(_WORKFLOW_BINDINGS)
    assert (_BUNDLE / "patches/binding_catalog.patch").is_file()
