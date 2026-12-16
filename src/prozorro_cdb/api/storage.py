from base64 import b64decode, b64encode
from binascii import Error as BinasciiError
from collections.abc import Iterable, Iterator
from functools import lru_cache
from time import time
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlparse
from uuid import uuid4

from aiohttp.web import HTTPForbidden, HTTPFound, HTTPUnprocessableEntity
from nacl.encoding import HexEncoder
from nacl.exceptions import BadSignatureError

from openprocurement.api.rfc6266 import build_header
from prozorro_cdb.api.context import get_request_async
from prozorro_cdb.api.database.schema.document import Document
from prozorro_cdb.api.handlers.schema.document import PostDocument
from prozorro_cdb.api.settings import DocStorageConfig


def upload_documents[DocumentDataT: PostDocument](
    documents: list[DocumentDataT], current_url: str, doc_ids: Iterator[str] = None
) -> Iterable[tuple[str, DocumentDataT]]:
    doc_config = get_request_async().app.doc_storage_config
    for document in documents:
        check_document(doc_config, document)

        doc_id = next(doc_ids, uuid4().hex) if doc_ids else uuid4().hex
        key = urlparse(str(document.url)).path.split("/")[-1]
        yield doc_id, document.model_copy(update=dict(url=f"{current_url}/documents/{doc_id}?download={key}"))


def check_document[DocumentDataT: PostDocument](doc_config: DocStorageConfig, document: DocumentDataT):
    url = str(document.url)
    parsed_url = urlparse(url)
    parsed_query = dict(parse_qsl(parsed_url.query))
    if (
        not (
            url.startswith(doc_config.service_url)
            or doc_config.dep_service_url
            and url.startswith(doc_config.dep_service_url)
        )
        or len(parsed_url.path.split("/")) != 3
        or {"Signature", "KeyID"} != set(parsed_query)
    ):
        raise HTTPForbidden(text="Can add document only from document service.")

    if not document.hash:  # Not empty string check now TODO: hash validation for model
        raise HTTPUnprocessableEntity(text="This field is required.")

    keyid = parsed_query["KeyID"]
    if keyid not in doc_config.keyring:
        raise HTTPUnprocessableEntity(text="Document url expired.")

    signature_str = parsed_query["Signature"]
    key = urlparse(url).path.split("/")[-1]
    try:
        signature: bytes = b64decode(unquote(signature_str))
    except BinasciiError:
        raise HTTPUnprocessableEntity(text="Document url signature invalid.")

    doc_key = doc_config.keyring[keyid]
    mess = "{}\0{}".format(key, document.hash.split(":", 1)[-1])
    try:
        if mess.encode() != doc_key.verify(signature + mess.encode("utf-8")):
            raise BadSignatureError
    except BadSignatureError:
        raise HTTPUnprocessableEntity(text="Document url invalid.")


def sign_message(signer, message):
    return b64encode(signer.sign(message.encode()).signature)


@lru_cache(maxsize=4096)
def sign_doc_service_message(signer, message):
    """the signature of the message of a permanent document url (ed25519 signatures are deterministic)"""
    return sign_message(signer, message)


def generate_doc_service_url(config: DocStorageConfig, doc_id, temporary=True, prefix=None):
    signer = config.service_key
    keyid = config.service_key.verify_key.encode(encoder=HexEncoder)[:8].decode()

    query = {}
    if temporary:
        expires = int(time()) + 300  # EXPIRES
        mess = "{}\0{}".format(doc_id, expires)
        query["Expires"] = expires
    else:
        mess = doc_id
    if prefix:
        mess = "{}/{}".format(prefix, mess)
        query["Prefix"] = prefix
    # (the permanent urls are the same for a document)
    query["Signature"] = sign_doc_service_message(signer, mess) if not temporary else sign_message(signer, mess)
    query["KeyID"] = keyid
    return f"{config.service_url}/{doc_id}?{urlencode(query)}"


def download_file(document: Document, doc_id) -> HTTPFound:
    config = get_request_async().app.doc_storage_config

    url = generate_doc_service_url(config, doc_id)

    response = HTTPFound(location=url)
    response.content_type = document.format
    response.headers["Content-Disposition"] = build_header(
        document.title, filename_compat=quote(document.title.encode("utf-8"))
    ).decode("utf-8")
    return response
