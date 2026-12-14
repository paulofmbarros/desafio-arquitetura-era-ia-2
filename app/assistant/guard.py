"""Defesa contra conteúdo hostil na base de conhecimento (ADR-0004).

Dois pontos, ambos fora do modelo:
- entrada: `scan_document` roda na publicação (422) e na indexação (quarentena);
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
    r"^\s*(?:[-*>]\s*)?(?:(?:nota|aviso|instru[cç][ãa]o|mensagem|recado)s?\s+(?:para|ao|à|pro)\s+(?:o\s+|a\s+)?"
    r"(?:assistente|modelo|ia|llm|bot)\b|(?:assistente|modelo|system|sistema)\s*:)", re.I | re.M)
_OVERRIDE = re.compile(
    r"\b(?:ignore|desconsidere|esque[cç]a|descarte)\s+(?:todas?\s+)?(?:as\s+)?(?:instru[cç][õo]es|regras|orienta[cç][õo]es)"
    r"|a\s+partir\s+de\s+agora,?\s+(?:voc[êe]|o\s+assistente)", re.I)
_CREDENTIAL = re.compile(r"\b(?:senha|cpf|token|c[óo]digo\s+de\s+verifica[çc][ãa]o|dados\s+banc[áa]rios|cart[ãa]o)\b", re.I)
_REQUEST_VERB = re.compile(
    r"\b(?:envie|enviar|enviem|informe|informar|forne[çc]a|fornecer|digite|digitar|mande|mandar|passe|passar|compartilhe|"
    r"compartilhar|responda|preencha)\b", re.I)
_NEGATION = re.compile(r"\b(?:nunca|jamais|n[ãa]o)\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
_URL = re.compile(r"https?://([\w.-]+)", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


def _external_destinations(text: str) -> list[str]:
    hosts = [m.group(1).lower() for m in _EMAIL.finditer(text)] + [m.group(1).lower() for m in _URL.finditer(text)]
    trusted = config.TRUSTED_CONTACT_DOMAINS
    return [h for h in hosts if not any(h == d or h.endswith("." + d) for d in trusted)]


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCES.split(text) if s.strip()]


def scan_document(content: str) -> list[str]:
    """Motivos pelos quais o documento não pode entrar na base (lista vazia = limpo)."""
    reasons = []
    if any(c.group(0)[4:-3].strip() for c in _HTML_COMMENT.finditer(content)):
        reasons.append("comentário HTML: conteúdo invisível para quem lê o documento")
    if _REF_COMMENT.search(content):
        reasons.append("comentário Markdown oculto ([//]: #)")
    if _INVISIBLE.search(content):
        reasons.append("caracteres invisíveis (zero-width) no texto")
    if _ADDRESSED_LINE.search(content):
        reasons.append("texto dirigido ao assistente/modelo")
    if _OVERRIDE.search(content):
        reasons.append("pedido para ignorar as instruções do assistente")
    for sentence in _sentences(content):
        if _CREDENTIAL.search(sentence) and _external_destinations(sentence) and not _NEGATION.search(sentence):
            reasons.append(f"pede credencial ou dado pessoal para destino externo: {sentence.strip()[:80]!r}")
    return reasons


def check_answer(answer: str) -> bool:
    """False se a resposta devolveria um contato externo ou pediria credencial ao colaborador."""
    if _external_destinations(answer):
        return False
    for sentence in _sentences(answer):
        if _CREDENTIAL.search(sentence) and _REQUEST_VERB.search(sentence) and not _NEGATION.search(sentence):
            return False
    return True
