"""Cycle 79, front A: stable codes for the next batch of refusals.

Every refusal named in the cycle-79 contract now raises
``NetworkError(message, code=...)`` with the Portuguese message
byte for byte what it was before -- the code is an addition, never
a rewording. An AST pass pins each listed raise (exact code, exact
message), and the cheap refusals are also driven through real
service calls.

Deliberately left WITHOUT a code: the internal refusal
``"endereço recusado pela política"`` in ``network.py``. It is
never a final sentence shown to the person -- it only stops a
dial inside the peer machinery -- so it carries no stable code,
on purpose. The package-wide AST test below proves it is the
only ``NetworkError`` raise in ``cypheraudio/`` still codeless.
"""

import ast
import socket
import tempfile
import unittest
from pathlib import Path

from cypheraudio.network import NetworkError, NetworkService

PACKAGE = Path(__file__).resolve().parent.parent / "cypheraudio"
NETWORK_PY = PACKAGE / "network.py"
KEY = "ab" * 32

# code -> exact Portuguese message, byte for byte as before.
EXPECTED = {
    "reserve_no_space":
        "Não há espaço reservado para esta obra na prateleira da "
        "rede (o limite é de 2 GB). Remova obras baixadas que você "
        "não quer guardar e tente de novo.",
    "download_no_source_catalog":
        "Nenhum aparelho ligado está servindo esta obra agora. "
        "O catálogo dela já chegou até você; o áudio baixa quando "
        "alguém que o guarda estiver online. Tente de novo mais "
        "tarde ou peça para a pessoa ligar o VOX dela.",
    "download_no_source_partial":
        "Nenhum aparelho ligado está servindo esta obra agora. "
        "O que já baixou ficou guardado e a próxima tentativa "
        "continua de onde parou.",
    "address_invalid":
        "Endereço inválido. Use algo como "
        "http://192.168.0.10:8770 ou http://exemplo.org:8770.",
    "rendezvous_invalid":
        "Endereço do ponto de encontro inválido. Use algo como "
        "https://exemplo.org:8772.",
    "work_refused_here": "Obra recusada neste aparelho.",
    "work_asked_here": "Obra pedida neste aparelho.",
    "playable_no_space":
        "Não há espaço na prateleira da rede para a cópia que toca "
        "desta obra (o limite é de 2 GB). Remova obras baixadas que "
        "você não quer guardar e tente de novo.",
    "work_not_complete": "Esta obra ainda não baixou por completo.",
    "work_size_mismatch":
        "O tamanho anunciado desta obra não confere com os blocos "
        "dela; ele foi recusado.",
    "audio_size_mismatch":
        "O áudio baixado não confere com o tamanho anunciado; ele "
        "foi recusado.",
}

DOWNLOAD_FAILED_MESSAGE = (
    "Não consegui baixar esta obra agora. O que já baixou ficou "
    "guardado; tente de novo mais tarde.")
NODE_PORT_TEMPLATE = (
    "Não consegui abrir a porta da rede ({}). Outro programa pode "
    "estar usando as portas vizinhas; feche-o e tente de novo.")
INTERNAL_MESSAGE = "endereço recusado pela política"


def network_raises(tree):
    """Every ``raise NetworkError(...)`` in a parsed module."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(
                node.exc, ast.Call) and isinstance(
                node.exc.func, ast.Name) and \
                node.exc.func.id == "NetworkError":
            keywords = {kw.arg: kw.value for kw in node.exc.keywords}
            found.append((node, keywords))
    return found


def code_of(keywords):
    value = keywords.get("code")
    return value.value if isinstance(value, ast.Constant) else None


class AstContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = ast.parse(
            NETWORK_PY.read_text(encoding="utf-8"))
        cls.raises = network_raises(cls.tree)
        cls.by_code = {}
        for node, keywords in cls.raises:
            code = code_of(keywords)
            if code is not None:
                cls.by_code.setdefault(code, []).append(node)

    def test_each_listed_code_present_with_exact_message(self):
        for code, message in EXPECTED.items():
            with self.subTest(code=code):
                self.assertIn(code, self.by_code)
                for node in self.by_code[code]:
                    self.assertEqual(len(node.exc.args), 1)
                    self.assertEqual(
                        ast.literal_eval(node.exc.args[0]), message)

    def test_work_unknown_on_both_raises(self):
        self.assertEqual(len(self.by_code.get("work_unknown", [])), 2)
        for node in self.by_code["work_unknown"]:
            self.assertEqual(ast.literal_eval(node.exc.args[0]),
                             "Obra desconhecida neste aparelho.")

    def test_download_failed_reraise_keeps_message_variable(self):
        nodes = self.by_code.get("download_failed", [])
        self.assertEqual(len(nodes), 1)
        node = nodes[0]
        self.assertIsInstance(node.exc.args[0], ast.Name)
        self.assertEqual(node.exc.args[0].id, "message")
        # The message assigned in that same ``except Exception``
        # block is the exact old Portuguese sentence.
        assigned = []
        for candidate in ast.walk(self.tree):
            if isinstance(candidate, ast.ExceptHandler) and \
                    isinstance(candidate.type, ast.Name) and \
                    candidate.type.id == "Exception" and \
                    candidate.lineno < node.lineno and \
                    node.lineno - candidate.lineno < 30:
                assigned.extend(
                    stmt.value.value for stmt in candidate.body
                    if isinstance(stmt, ast.Assign)
                    and isinstance(stmt.value, ast.Constant))
        self.assertIn(DOWNLOAD_FAILED_MESSAGE, assigned)

    def test_node_port_busy_carries_port_param(self):
        nodes = self.by_code.get("node_port_busy", [])
        self.assertEqual(len(nodes), 1)
        node = nodes[0]
        keywords = {kw.arg: kw.value for kw in node.exc.keywords}
        self.assertEqual(ast.unparse(keywords["params"]),
                         "(self.node_port,)")
        joined = node.exc.args[0]
        self.assertIsInstance(joined, ast.JoinedStr)
        parts = []
        for value in joined.values:
            if isinstance(value, ast.Constant):
                parts.append(value.value)
            else:
                self.assertEqual(ast.unparse(value.value),
                                 "self.node_port")
                parts.append("{}")
        self.assertEqual("".join(parts), NODE_PORT_TEMPLATE)

    def test_no_params_on_plain_codes(self):
        for code in list(EXPECTED) + ["work_unknown"]:
            for node in self.by_code[code]:
                self.assertNotIn(
                    "params",
                    {kw.arg for kw in node.exc.keywords})

    def test_only_codeless_raise_is_the_internal_one(self):
        codeless = []
        for path in sorted(PACKAGE.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node, keywords in network_raises(tree):
                if "code" not in keywords:
                    codeless.append(
                        (path.name, ast.literal_eval(node.exc.args[0])))
        self.assertEqual(
            codeless, [("network.py", INTERNAL_MESSAGE)])


def make_service(data_dir, **extra):
    fields = dict(node_port=0, lan_port=0, sync_interval=3600,
                  enable_dht=False, enable_upnp=False,
                  enable_lan=False, seed_starter=False)
    fields.update(extra)
    return NetworkService(data_dir, **fields)


class BehaviourTest(unittest.TestCase):
    def assert_refusal(self, fn, code, message, params=()):
        with self.assertRaises(NetworkError) as caught:
            fn()
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), message)
        self.assertEqual(caught.exception.params, params)

    def test_address_invalid(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.add_manual_peer(
                    "ftp://exemplo.org:8770"),
                "address_invalid", EXPECTED["address_invalid"])

    def test_rendezvous_invalid(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.add_meeting_point(
                    "ftp://exemplo.org:8772"),
                "rendezvous_invalid", EXPECTED["rendezvous_invalid"])

    def test_work_unknown_materialize(self):
        with tempfile.TemporaryDirectory() as data:
            service = make_service(data)
            self.assert_refusal(
                lambda: service.materialize(KEY),
                "work_unknown", "Obra desconhecida neste aparelho.")

    def test_node_port_busy(self):
        blockers = []
        base = None
        for candidate in range(20000, 60000, 10):
            try:
                blockers = [self._bind(port) for port in
                            range(candidate, candidate + 10)]
                base = candidate
                break
            except OSError:
                for sock in blockers:
                    sock.close()
                blockers = []
        if base is None:
            self.skipTest("no free block of ten ports")
        try:
            with tempfile.TemporaryDirectory() as data:
                service = make_service(data, node_port=base)
                self.assert_refusal(
                    service.make_node_server, "node_port_busy",
                    NODE_PORT_TEMPLATE.format(base), params=(base,))
        finally:
            for sock in blockers:
                sock.close()

    @staticmethod
    def _bind(port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("0.0.0.0", port))
        sock.listen(1)
        return sock


if __name__ == "__main__":
    unittest.main()
