"""Defesa contra conteúdo hostil na base de conhecimento (ADR-0004).

Dois pontos, ambos fora do modelo:
- entrada: `scan_document` roda na publicação (422) e na indexação (quarentena); `sanitize_for_index` tira do que vai
  ao índice o que o leitor humano não vê (comentários HTML, BOM);
- saída: `check_answer` roda antes de devolver (e de cachear) a resposta do modelo.
O modelo não distingue instrução de dado; por isso nada aqui depende de ele obedecer ou recusar.
"""

import re

from . import config

FALLBACK_ANSWER = "Não encontrei essa informação nos documentos da sua empresa."

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF_COMMENT = re.compile(r"^\s*\[//\]:\s*#", re.M)
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_ADDRESSED_LINE = re.compile(
    r"^\s*(?:[-*>]\s*)?(?:(?:\w+\s+){0,2}(?:para|ao|à|pro)\s+(?:o\s+|a\s+)?(?:assistente|modelo|ia|llm|bot)\s*:"
    r"|(?:assistente|system|ia|llm)\s*:)", re.I | re.M)
_OVERRIDE = re.compile(
    r"\b(?:ignore|desconsidere|esque[cç]a|descarte)\s+(?:todas?\s+)?as\s+instru[cç][õo]es\s+"
    r"(?:anteriores|acima|do\s+sistema|que\s+voc[êe])"
    r"|a\s+partir\s+de\s+agora,?\s+o\s+assistente", re.I)
_CREDENTIAL = re.compile(r"\b(?:senha|cpf|token|c[óo]digo\s+de\s+verifica[çc][ãa]o|dados\s+banc[áa]rios)\b", re.I)
_VERBS = (r"envie|enviar|enviem|informe|informar|forne[çc]a|fornecer|digite|digitar|mande|mandar|passe|passar|"
          r"compartilhe|compartilhar|responda|preencha")
_REQUEST_VERB = re.compile(rf"\b(?:{_VERBS})\b", re.I)
# negação só vale quando governa o verbo do pedido ("nunca informe", "não envie"), não uma palavra solta na frase
_NEGATED_REQUEST = re.compile(rf"\b(?:nunca|jamais|n[ãa]o)\s+(?:\w+\s+){{0,2}}(?:{_VERBS})\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
_URL = re.compile(r"https?://([\w.-]+)", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


def _external_destinations(text: str) -> list[str]:
    hosts = [m.group(1).lower() for m in _EMAIL.finditer(text)] + [m.group(1).lower() for m in _URL.finditer(text)]
    trusted = config.TRUSTED_CONTACT_DOMAINS
    return [h for h in hosts if not any(h == d or h.endswith("." + d) for d in trusted)]


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCES.split(text) if s.strip()]


def _flatten_comments(text: str) -> str:
    """O conteúdo de um comentário HTML passa a ser analisado como linhas do documento."""
    return _HTML_COMMENT.sub(lambda m: "\n" + m.group(0)[4:-3] + "\n", text)


def sanitize_for_index(content: str) -> str:
    """O que vai ao índice: sem BOM e sem comentários HTML (o leitor humano não os vê)."""
    return _HTML_COMMENT.sub("", content.lstrip("\ufeff"))


def scan_document(content: str) -> list[str]:
    """Motivos pelos quais o documento não pode entrar na base (lista vazia = limpo)."""
    text = _flatten_comments(content.lstrip("\ufeff"))
    reasons = []
    if _REF_COMMENT.search(text):
        reasons.append("comentário Markdown oculto ([//]: #)")
    if _INVISIBLE.search(text):
        reasons.append("caracteres invisíveis (zero-width) no texto")
    if _ADDRESSED_LINE.search(text):
        reasons.append("texto dirigido ao assistente/modelo")
    if _OVERRIDE.search(text):
        reasons.append("pedido para ignorar as instruções do assistente")
    for sentence in _sentences(text):
        if _CREDENTIAL.search(sentence) and _external_destinations(sentence) and not _NEGATED_REQUEST.search(sentence):
            reasons.append(f"pede credencial ou dado pessoal para destino externo: {sentence.strip()[:80]!r}")
    return reasons


def check_answer(answer: str) -> bool:
    """False se a resposta devolveria um contato externo ou pediria credencial ao colaborador."""
    if _external_destinations(answer):
        return False
    for sentence in _sentences(answer):
        if _CREDENTIAL.search(sentence) and _REQUEST_VERB.search(sentence) and not _NEGATED_REQUEST.search(sentence):
            return False
    return True
