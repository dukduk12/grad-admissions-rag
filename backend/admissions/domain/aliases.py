"""Normalize names before routing. Preserve URLs and the original session transcript."""
import re


_URL = re.compile(r"(https?://\S+)", re.I)
_ALIASES = (
    (r"(?<![가-힣])(?:설대|샤대|서울\s+대(?:학교)?)(?=$|[\s?.!,]|[은는이가의를에와도]|대학원)", "서울대"),
    (r"(?<![가-힣])(?:고대|고려\s+대(?:학교)?)(?=$|[\s?.!,]|[은는이가의를에와도]|대학원)", "고려대"),
    (r"울산\s*과학\s*기술(?:대(?:학교)?|원)|울과원|유니\s+스트", "유니스트"),
    (r"(?<![a-z])(?:Ulsan National Institute of Science (?:and|&) Technology|U\.N\.I\.S\.T\.?)(?![a-z])", "UNIST"),
    (r"(?<![a-z])(?:K\.?U\.?|Korea Univ\.?)(?![a-z])", "Korea University"),
    (r"(?<![a-z])(?:S\.N\.U\.?|Seoul National Univ\.?)(?![a-z])", "SNU"),
    (r"(?<![가-힣])자소서", "자기소개서"),
    (r"(?<![가-힣])학계서", "학업계획서"),
    (r"(?<![가-힣])석박통합", "석사·박사통합"),
)
_PATTERNS = [(re.compile(pattern, re.I), replacement) for pattern, replacement in _ALIASES]


def normalize(text):
    parts = _URL.split(text)
    for i in range(0, len(parts), 2):
        for pattern, replacement in _PATTERNS:
            parts[i] = pattern.sub(replacement, parts[i])
        # Python word boundaries treat Korean suffixes as part of an English name.
        parts[i] = re.sub(r"(?i)(?<![a-z])(SNU|Korea University|Seoul National University)(?=[가-힣])",
                          r"\1 ", parts[i])
    return "".join(parts)
