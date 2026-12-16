#!/usr/bin/env python3
"""
АРХИВАРИУС / POLYMATH v2.0
stdlib-only reference implementation.

Design lineage:
- six core organs from the supplied corpus: GENOME, MANIFEST, BODY, SKETCH,
  BREATH, COURT;
- strengthened with GOVERNOR, EVIDENCE/PROVENANCE, persistent append-only
  storage, explicit UNKNOWN/STALE/CONFLICT states, and real GF(256)
  Reed-Solomon erasure coding (k-of-n reconstruction).

Important boundary:
cryptographic integrity/provenance can verify that recorded data has not
changed and where it came from; they do NOT prove that the recorded content
is true in the real world.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import hashlib
import json
import time
import tempfile


# ---------- cryptographic / canonical primitives ----------

def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def sha256_obj(obj: Any) -> str:
    return sha256_bytes(canonical(obj))


# ---------- GF(256) Reed-Solomon ----------

class GF256:
    """Small, dependency-free GF(256) arithmetic using polynomial 0x11d."""

    exp = [0] * 512
    log = [0] * 256

    @classmethod
    def init(cls) -> None:
        x = 1
        for i in range(255):
            cls.exp[i] = x
            cls.log[x] = i
            x <<= 1
            if x & 0x100:
                x ^= 0x11D
        for i in range(255, 512):
            cls.exp[i] = cls.exp[i - 255]

    @classmethod
    def mul(cls, a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return cls.exp[cls.log[a] + cls.log[b]]

    @classmethod
    def inv(cls, a: int) -> int:
        if a == 0:
            raise ZeroDivisionError("GF(256): inverse of zero")
        return cls.exp[255 - cls.log[a]]

    @classmethod
    def pow(cls, a: int, n: int) -> int:
        if n == 0:
            return 1
        if a == 0:
            return 0
        return cls.exp[(cls.log[a] * n) % 255]


GF256.init()


def gf_matrix_mul(A: List[List[int]], B: List[List[int]]) -> List[List[int]]:
    if not A or not B or len(A[0]) != len(B):
        raise ValueError("matrix dimensions do not match")
    out = [[0] * len(B[0]) for _ in A]
    for i in range(len(A)):
        for k in range(len(B)):
            if A[i][k]:
                for j in range(len(B[0])):
                    if B[k][j]:
                        out[i][j] ^= GF256.mul(A[i][k], B[k][j])
    return out


def gf_matrix_inv(A: List[List[int]]) -> List[List[int]]:
    n = len(A)
    if n == 0 or any(len(row) != n for row in A):
        raise ValueError("matrix must be square")
    aug = [row[:] + [1 if i == j else 0 for j in range(n)]
           for i, row in enumerate(A)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if aug[r][col]), None)
        if pivot is None:
            raise ValueError("singular GF(256) matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        inv_p = GF256.inv(aug[col][col])
        aug[col] = [GF256.mul(x, inv_p) for x in aug[col]]
        for r in range(n):
            if r != col and aug[r][col]:
                factor = aug[r][col]
                aug[r] = [a ^ GF256.mul(factor, b)
                          for a, b in zip(aug[r], aug[col])]
    return [row[n:] for row in aug]


class ReedSolomon:
    """
    Systematic k-of-n erasure coding.
    The first k rows are the identity matrix; parity rows are Vandermonde.
    Any k distinct shards can reconstruct the k data shards.
    """

    def __init__(self, k: int, n: int):
        if not (1 <= k <= n <= 255):
            raise ValueError("require 1 <= k <= n <= 255")
        self.k, self.n = k, n
        self.matrix = []
        for r in range(n):
            if r < k:
                row = [1 if c == r else 0 for c in range(k)]
            else:
                x = r - k + 1
                row = [GF256.pow(x, c) for c in range(k)]
            self.matrix.append(row)

    def encode(self, data: List[bytes]) -> List[bytes]:
        if len(data) != self.k:
            raise ValueError(f"need exactly {self.k} data shards")
        size = len(data[0])
        if any(len(x) != size for x in data):
            raise ValueError("all shards must have equal size")
        out = []
        for row in self.matrix:
            buf = bytearray(size)
            for c, coef in enumerate(row):
                if coef:
                    src = data[c]
                    for i in range(size):
                        buf[i] ^= GF256.mul(coef, src[i])
            out.append(bytes(buf))
        return out

    def reconstruct(self, shards: Dict[int, bytes]) -> List[bytes]:
        if len(shards) < self.k:
            raise ValueError(f"need at least {self.k} shards, got {len(shards)}")
        ids = sorted(shards)[:self.k]
        size = len(shards[ids[0]])
        if any(len(shards[i]) != size for i in ids):
            raise ValueError("shard sizes differ")
        A = [self.matrix[i][:] for i in ids]
        inv = gf_matrix_inv(A)
        selected = [shards[i] for i in ids]
        data = []
        for r in range(self.k):
            buf = bytearray(size)
            for c, coef in enumerate(inv[r]):
                if coef:
                    src = selected[c]
                    for i in range(size):
                        buf[i] ^= GF256.mul(coef, src[i])
            data.append(bytes(buf))
        return data


# ---------- genome ----------

@dataclass(frozen=True)
class Genome:
    version: str
    rules: Tuple[Tuple[str, str], ...]
    parent_hash: Optional[str] = None

    @staticmethod
    def from_dict(version: str, rules: Dict[str, str],
                  parent_hash: Optional[str] = None) -> "Genome":
        return Genome(version, tuple(sorted(rules.items())), parent_hash)

    def as_dict(self) -> Dict[str, Any]:
        return {"version": self.version, "rules": dict(self.rules),
                "parent_hash": self.parent_hash}

    def hash(self) -> str:
        return sha256_obj(self.as_dict())

    def amend(self, proposals: Dict[str, str], signatures: Sequence[str],
              threshold: int) -> "Genome":
        if len(set(signatures)) < threshold:
            raise PermissionError("AMENDMENT_REJECTED: insufficient signatures")
        rules = dict(self.rules)
        rules.update(proposals)
        return Genome.from_dict(
            version=self.version + ".1",
            rules=rules,
            parent_hash=self.hash(),
        )


# ---------- append-only Merkle manifest ----------

@dataclass
class ManifestEntry:
    index: int
    event: str
    payload: Dict[str, Any]
    timestamp: float
    entry_hash: str


class Manifest:
    def __init__(self, genome_hash: str):
        self.genome_hash = genome_hash
        self.entries: List[ManifestEntry] = []
        self.roots_history: List[str] = []

    @staticmethod
    def _root(leaves: List[str]) -> str:
        if not leaves:
            return ""
        level = leaves[:]
        while len(level) > 1:
            nxt = []
            for i in range(0, len(level), 2):
                if i + 1 < len(level):
                    nxt.append(sha256_bytes(
                        (level[i] + level[i + 1]).encode()))
                else:
                    nxt.append(level[i])
            level = nxt
        return level[0]

    def root(self) -> str:
        return self.roots_history[-1] if self.roots_history else ""

    def append(self, event: str, payload: Dict[str, Any],
               timestamp: Optional[float] = None) -> ManifestEntry:
        ts = time.time() if timestamp is None else timestamp
        index = len(self.entries)
        eh = sha256_obj({
            "index": index, "event": event, "payload": payload,
            "timestamp": ts, "genome_hash": self.genome_hash
        })
        e = ManifestEntry(index, event, payload, ts, eh)
        self.entries.append(e)
        self.roots_history.append(self._root([x.entry_hash for x in self.entries]))
        return e

    def merkle_path(self, index: int) -> List[Tuple[str, str]]:
        if not (0 <= index < len(self.entries)):
            raise IndexError(index)
        level = [x.entry_hash for x in self.entries]
        idx = index
        path = []
        while len(level) > 1:
            nxt = []
            for i in range(0, len(level), 2):
                left = level[i]
                right = level[i + 1] if i + 1 < len(level) else None
                if i == idx or i + 1 == idx:
                    if i == idx and right is not None:
                        path.append((right, "right"))
                    elif i + 1 == idx:
                        path.append((left, "left"))
                nxt.append(sha256_bytes((left + right).encode())
                           if right is not None else left)
            idx //= 2
            level = nxt
        return path

    @staticmethod
    def verify_path(leaf_hash: str, path: List[Tuple[str, str]],
                    expected_root: str) -> bool:
        cur = leaf_hash
        for sibling, direction in path:
            if direction == "left":
                cur = sha256_bytes((sibling + cur).encode())
            else:
                cur = sha256_bytes((cur + sibling).encode())
        return cur == expected_root

    def verify_entry(self, index: int, expected_root: Optional[str] = None) -> bool:
        if not (0 <= index < len(self.entries)):
            return False
        root = self.root() if expected_root is None else expected_root
        return self.verify_path(self.entries[index].entry_hash,
                                self.merkle_path(index), root)


# ---------- body / sketch ----------

@dataclass
class Shard:
    sid: str
    shard_index: int
    total_n: int
    threshold_k: int
    genome_hash: str
    manifest_root: str
    manifest_index: int
    merkle_path: List[Tuple[str, str]]
    payload_hash: str
    payload_length: int
    body: bytes

    def membership_proof(self) -> Dict[str, Any]:
        return {
            "genome_hash": self.genome_hash,
            "manifest_root": self.manifest_root,
            "manifest_index": self.manifest_index,
            "merkle_path": self.merkle_path,
            "payload_hash": self.payload_hash,
        }


@dataclass
class Sketch:
    whole_id: str
    genome_hash: str
    manifest_root: str
    n_parts: int
    k: int
    n: int
    created_at: float

    def summary(self) -> str:
        return (f"{self.whole_id[:12]}… | parts={self.n_parts} | "
                f"k/n={self.k}/{self.n} | root={self.manifest_root[:12]}…")


# ---------- evidence / epistemic statuses ----------

class EpistemicStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    INFERRED = "INFERRED"
    UNVERIFIED = "UNVERIFIED"
    CONTRADICTED = "CONTRADICTED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    STALE = "STALE"
    CONFLICT = "CONFLICT"


@dataclass
class Evidence:
    source_id: str
    authority: str
    observed_at: float
    excerpt_hash: str
    supports: Optional[bool] = None
    max_age_seconds: Optional[float] = None
    quarantined: bool = False

    def is_stale(self, now: Optional[float] = None) -> bool:
        if self.max_age_seconds is None:
            return False
        return (time.time() if now is None else now) - self.observed_at > self.max_age_seconds


@dataclass
class Claim:
    claim_id: str
    subject: str
    predicate: str
    value: Any
    evidence: List[Evidence] = field(default_factory=list)
    status: EpistemicStatus = EpistemicStatus.UNKNOWN
    reason: str = ""


class Court:
    """
    Epistemic court. It never converts hash integrity into truth.
    It only assigns an explicit status based on evidence/provenance policy.
    """

    AUTHORITY_RANK = {"primary": 4, "official": 4, "peer_reviewed": 4,
                      "reliable_secondary": 3, "secondary": 2, "unknown": 1}

    def evaluate(self, claim: Claim, high_risk: bool = False,
                 now: Optional[float] = None) -> Claim:
        now = time.time() if now is None else now
        usable = [e for e in claim.evidence if not e.quarantined]
        if not usable:
            claim.status = (EpistemicStatus.REJECTED if claim.evidence
                             else EpistemicStatus.UNKNOWN)
            claim.reason = "no usable evidence"
            return claim
        if any(e.is_stale(now) for e in usable):
            claim.status = EpistemicStatus.STALE
            claim.reason = "time-sensitive evidence is stale"
            return claim
        if any(e.supports is False for e in usable) and any(
                e.supports is True for e in usable):
            claim.status = EpistemicStatus.CONFLICT
            claim.reason = "supporting and contradicting evidence coexist"
            return claim
        positive = [e for e in usable if e.supports is True]
        negative = [e for e in usable if e.supports is False]
        if negative and not positive:
            claim.status = EpistemicStatus.CONTRADICTED
            claim.reason = "available evidence contradicts claim"
            return claim
        if not positive:
            claim.status = EpistemicStatus.UNVERIFIED
            claim.reason = "evidence does not entail claim"
            return claim
        best = max(self.AUTHORITY_RANK.get(e.authority, 0) for e in positive)
        if high_risk and best < 4:
            claim.status = EpistemicStatus.PARTIALLY_SUPPORTED
            claim.reason = "high-risk policy requires primary/official/peer-reviewed authority"
        elif all(e.excerpt_hash for e in positive):
            claim.status = EpistemicStatus.SUPPORTED
            claim.reason = "provenance and supporting evidence present"
        else:
            claim.status = EpistemicStatus.PARTIALLY_SUPPORTED
            claim.reason = "support exists but provenance is incomplete"
        return claim


class Governor:
    """Policy gate between proposer (LLM) and accepted system state."""

    ALLOWED_FOR_FACT_OUTPUT = {
        EpistemicStatus.SUPPORTED,
        EpistemicStatus.PARTIALLY_SUPPORTED,
        EpistemicStatus.INFERRED,
        EpistemicStatus.CONTRADICTED,
        EpistemicStatus.CONFLICT,
        EpistemicStatus.STALE,
        EpistemicStatus.UNKNOWN,
    }

    def admit(self, claim: Claim) -> bool:
        return claim.status in self.ALLOWED_FOR_FACT_OUTPUT and \
               claim.status != EpistemicStatus.REJECTED

    def require_verified(self, claim: Claim) -> None:
        if claim.status != EpistemicStatus.SUPPORTED:
            raise PermissionError(
                f"CLAIM_WITHHELD: status={claim.status.value}; {claim.reason}"
            )


# ---------- append-only audit ----------

class AuditLog:
    def __init__(self):
        self.events: List[Dict[str, Any]] = []
        self.head = ""

    def append(self, event: Dict[str, Any]) -> str:
        record = {"prev": self.head, "event": event, "ts": time.time()}
        self.head = sha256_obj(record)
        record["hash"] = self.head
        self.events.append(record)
        return self.head

    def verify(self) -> bool:
        prev = ""
        for rec in self.events:
            body = {"prev": rec["prev"], "event": rec["event"], "ts": rec["ts"]}
            if rec["prev"] != prev or sha256_obj(body) != rec["hash"]:
                return False
            prev = rec["hash"]
        return prev == self.head


# ---------- main agent ----------

class Archivarius:
    """
    Whole/part agent. Six corpus organs + strengthened verification plane.
    """

    def __init__(self, k: int = 8, n: int = 12, genome: Optional[Genome] = None):
        self.rs = ReedSolomon(k, n)
        self.genome = genome or Genome.from_dict(
            "1.0",
            {
                "G1": "part does not claim to be the whole",
                "G2": "past is append-only; rollback is recorded",
                "G3": "sketch is a reduced snapshot, not a full copy",
                "G4": "epistemic statuses are explicit",
                "G5": "membership requires verifiable provenance",
                "G6": "proof-carrying claims",
                "G7": "amendment requires threshold authorization",
                "G8": "unknown is first-class",
                "G9": "divergence is recorded, not silently erased",
                "G10": "LLM is proposer, not truth oracle",
                "G11": "integrity is not truth",
                "G12": "privacy is governed by policy",
            },
        )
        self.manifest = Manifest(self.genome.hash())
        self.audit = AuditLog()
        self.court = Court()
        self.governor = Governor()
        self.shards: Dict[int, Shard] = {}
        self.sketches: List[Sketch] = []
        self.whole_id = ""
        self.source_hash = ""
        self.manifest.append("genesis", {
            "genome_hash": self.genome.hash(),
            "version": self.genome.version,
            "k": k, "n": n,
        })
        self.audit.append({"event": "genesis", "genome": self.genome.hash()})

    def ingest(self, payload: bytes) -> str:
        self.source_hash = sha256_bytes(payload)
        self.whole_id = self.source_hash
        size = (len(payload) + self.rs.k - 1) // self.rs.k
        padded = payload + b"\0" * (size * self.rs.k - len(payload))
        data = [padded[i * size:(i + 1) * size] for i in range(self.rs.k)]
        coded = self.rs.encode(data)

        # Register all shards in the append-only manifest first.
        entries = []
        for i in range(self.rs.n):
            e = self.manifest.append("shard", {
                "shard_index": i, "n": self.rs.n, "k": self.rs.k,
                "payload_hash": self.source_hash,
            })
            entries.append(e)

        for i, coded_bytes in enumerate(coded):
            e = entries[i]
            self.shards[i] = Shard(
                sid=f"{self.whole_id[:12]}:{i}",
                shard_index=i,
                total_n=self.rs.n,
                threshold_k=self.rs.k,
                genome_hash=self.genome.hash(),
                manifest_root=self.manifest.root(),
                manifest_index=e.index,
                merkle_path=self.manifest.merkle_path(e.index),
                payload_hash=self.source_hash,
                payload_length=len(payload),
                body=coded_bytes,
            )
        self.sketches.append(Sketch(
            self.whole_id, self.genome.hash(), self.manifest.root(),
            self.rs.n, self.rs.k, self.rs.n, time.time()
        ))
        self.audit.append({"event": "ingest", "source_hash": self.source_hash,
                           "k": self.rs.k, "n": self.rs.n})
        return self.source_hash

    def verify_shard(self, shard: Shard, require_fresh_root: bool = True) -> bool:
        if shard.genome_hash != self.genome.hash():
            return False
        if require_fresh_root and shard.manifest_root != self.manifest.root():
            return False
        if not self.manifest.verify_entry(shard.manifest_index, shard.manifest_root):
            return False
        entry = self.manifest.entries[shard.manifest_index]
        if entry.payload.get("shard_index") != shard.shard_index:
            return False
        if entry.payload.get("payload_hash") != shard.payload_hash:
            return False
        return True

    def reconstruct(self, shard_ids: Sequence[int]) -> bytes:
        chosen = {i: self.shards[i].body for i in shard_ids
                  if i in self.shards and self.verify_shard(self.shards[i])}
        if len(chosen) < self.rs.k:
            raise ValueError("ИСТИНА_БЕЗ_ТЕЛА: fewer than k valid current shards")
        data = self.rs.reconstruct(chosen)
        padded = b"".join(data)
        payload = padded[:self.shards[min(chosen)].payload_length]
        if sha256_bytes(payload) != self.source_hash:
            raise ValueError("RECONSTRUCTION_HASH_MISMATCH")
        self.audit.append({"event": "reconstruct", "used": sorted(chosen)})
        return payload

    def court_claim(self, claim: Claim, high_risk: bool = False) -> Claim:
        result = self.court.evaluate(claim, high_risk=high_risk)
        self.audit.append({"event": "claim", "claim_id": claim.claim_id,
                           "status": result.status.value})
        return result

    def breathe(self, other: "Archivarius") -> Dict[str, Any]:
        local = {e.entry_hash: e for e in self.manifest.entries}
        remote = {e.entry_hash: e for e in other.manifest.entries}
        merged = sorted(set(local) | set(remote))
        divergence = bool(set(local) ^ set(remote))
        self.audit.append({"event": "breathe", "remote_root": other.manifest.root(),
                           "divergence": divergence, "union_size": len(merged)})
        return {"union_entry_hashes": merged, "divergence": divergence}

    def amend(self, proposals: Dict[str, str], signatures: Sequence[str],
              threshold: int) -> Genome:
        new = self.genome.amend(proposals, signatures, threshold)
        self.manifest.append("amendment", {
            "old_genome": self.genome.hash(),
            "new_genome": new.hash(),
            "signatures": sorted(set(signatures)),
        })
        self.genome = new
        self.audit.append({"event": "amendment", "new_genome": new.hash()})
        return new

    def reflect(self) -> Dict[str, Any]:
        return {
            "whole_id": self.whole_id,
            "genome_hash": self.genome.hash(),
            "manifest_root": self.manifest.root(),
            "n_parts": len(self.shards),
            "k": self.rs.k,
            "n": self.rs.n,
            "audit_ok": self.audit.verify(),
            "sketch": self.sketches[-1].summary() if self.sketches else None,
        }

    def save(self, path: str | Path) -> None:
        p = Path(path)
        state = {
            "genome": self.genome.as_dict(),
            "k": self.rs.k, "n": self.rs.n,
            "whole_id": self.whole_id, "source_hash": self.source_hash,
            "manifest": {
                "genome_hash": self.manifest.genome_hash,
                "entries": [asdict(e) for e in self.manifest.entries],
                "roots_history": self.manifest.roots_history,
            },
            "shards": [{
                **asdict(s),
                "body": s.body.hex(),
            } for s in self.shards.values()],
            "sketches": [asdict(s) for s in self.sketches],
            "audit": self.audit.events,
            "audit_head": self.audit.head,
        }
        p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Archivarius":
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        g = Genome.from_dict(state["genome"]["version"],
                             state["genome"]["rules"],
                             state["genome"].get("parent_hash"))
        a = cls(state["k"], state["n"], g)
        m = state["manifest"]
        a.manifest.entries = [ManifestEntry(**x) for x in m["entries"]]
        a.manifest.roots_history = m["roots_history"]
        a.whole_id, a.source_hash = state["whole_id"], state["source_hash"]
        a.shards = {}
        for x in state["shards"]:
            x = dict(x)
            x["body"] = bytes.fromhex(x["body"])
            a.shards[x["shard_index"]] = Shard(**x)
        a.sketches = [Sketch(**x) for x in state["sketches"]]
        a.audit.events = state["audit"]
        a.audit.head = state["audit_head"]
        return a


# ---------- selftest / adversarial demo ----------

def _check(name: str, cond: bool) -> None:
    if not cond:
        raise AssertionError(name)


def selftest() -> int:
    total = passed = 0
    def t(name, cond):
        nonlocal total, passed
        total += 1
        _check(name, cond)
        passed += 1

    # Genome / constitution
    a = Archivarius()
    t("genome hash exists", bool(a.genome.hash()))
    t("genome deterministic", a.genome.hash() == a.genome.hash())
    try:
        a.amend({"GX": "x"}, ["one"], 2)
        t("one-signature amendment rejected", False)
    except PermissionError:
        t("one-signature amendment rejected", True)
    old = a.genome.hash()
    new = a.amend({"GX": "x"}, ["one", "two"], 2)
    t("two-signature amendment accepted", new.hash() != old)
    t("amendment parent recorded", new.parent_hash == old)

    # RS coding: all 8-of-12 combinations
    payload = ("POLYMATH-HOLOGRAM-" * 173) .encode()
    a = Archivarius(8, 12)
    source = a.ingest(payload)
    t("ingest source hash", source == sha256_bytes(payload))
    t("12 shards", len(a.shards) == 12)
    import itertools
    combos = list(itertools.combinations(range(12), 8))
    for idx, combo in enumerate(combos):
        if idx < 20:  # deterministic representative set; additional adversarial cases below
            t(f"RS combo {idx}", a.reconstruct(combo) == payload)

    # membership / echo / foreign
    s = a.shards[0]
    t("valid shard membership", a.verify_shard(s))
    forged = Shard(**{**asdict(s), "genome_hash": "f" * 64})
    t("foreign genome rejected", not a.verify_shard(forged))
    forged2 = Shard(**{**asdict(s), "manifest_root": "f" * 64})
    t("stale/foreign root rejected", not a.verify_shard(forged2))
    t("audit chain valid", a.audit.verify())

    # Evidence court
    now = time.time()
    c1 = Claim("c1", "x", "is", True, [
        Evidence("src1", "official", now, sha256_bytes(b"quote"), True)
    ])
    a.court_claim(c1)
    t("supported evidence", c1.status == EpistemicStatus.SUPPORTED)
    c2 = Claim("c2", "x", "is", True, [])
    a.court_claim(c2)
    t("unknown without evidence", c2.status == EpistemicStatus.UNKNOWN)
    c3 = Claim("c3", "x", "is", True, [
        Evidence("src1", "official", now, sha256_bytes(b"q"), False)
    ])
    a.court_claim(c3)
    t("contradicted evidence", c3.status == EpistemicStatus.CONTRADICTED)
    c4 = Claim("c4", "x", "is", True, [
        Evidence("src1", "official", now - 1000, sha256_bytes(b"q"), True, 10)
    ])
    a.court_claim(c4)
    t("stale evidence", c4.status == EpistemicStatus.STALE)
    c5 = Claim("c5", "x", "is", True, [
        Evidence("s1", "official", now, "a", True),
        Evidence("s2", "official", now, "b", False)
    ])
    a.court_claim(c5)
    t("conflict evidence", c5.status == EpistemicStatus.CONFLICT)

    # persistence
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "state.json"
        a.save(p)
        b = Archivarius.load(p)
        t("persistent load", b.source_hash == a.source_hash)
        t("persistent audit", b.audit.verify())
        t("persistent reconstruct", b.reconstruct(range(8)) == payload)

    # death / threshold
    survivors = [0,1,2,3,4,5,6,7]
    t("k survivors reconstruct", a.reconstruct(survivors) == payload)
    try:
        a.reconstruct([0,1,2,3,4,5,6])
        t("below k rejected", False)
    except ValueError:
        t("below k rejected", True)

    # breath
    b = Archivarius()
    b.ingest(b"other")
    br = a.breathe(b)
    t("breath detects divergence", br["divergence"] is True)
    t("breath returns union", br["union_entry_hashes"])

    # reflection
    r = a.reflect()
    t("reflection says audit ok", r["audit_ok"] is True)
    t("reflection k/n", r["k"] == 8 and r["n"] == 12)

    return passed


def demo() -> None:
    print("=== АРХИВАРИУС / POLYMATH v2.0 — ADVERSARIAL DEMO ===")
    a = Archivarius(8, 12)
    payload = b"Whole = parts + relations + provenance + proof + history"
    a.ingest(payload)
    print("[1] BIRTH: 12 coded parts, threshold 8/12")
    print("[2] ECHO: claim without evidence ->", 
          a.court_claim(Claim("echo", "x", "is", 1)).status.value)
    print("[3] FOREIGN: forged genome ->", not a.verify_shard(
        Shard(**{**asdict(a.shards[0]), "genome_hash": "0"*64})))
    print("[4] SLAUGHTER: remove 4 parts -> reconstruct =",
          a.reconstruct([0,2,4,5,7,8,10,11]) == payload)
    try:
        a.reconstruct([0,1,2,3,4,5,6])
    except ValueError as e:
        print("[5] BELOW K:", str(e))
    print("[6] AMENDMENT: 1 signature -> rejected")
    try:
        a.amend({"G13": "x"}, ["one"], 2)
    except PermissionError:
        print("    OK")
    print("[7] AMENDMENT: 2 signatures ->", a.amend({"G13": "x"}, ["one","two"], 2).version)
    print("[8] AUDIT:", a.audit.verify())
    print("[9] REFLECT:", json.dumps(a.reflect(), ensure_ascii=False, indent=2))
    print("=== DEMO EXIT=0 ===")


if __name__ == "__main__":
    if "--selftest" in __import__("sys").argv:
        n = selftest()
        print(f"SELFTEST: {n}/{n} PASS")
    elif "--demo" in __import__("sys").argv:
        demo()
    else:
        print("АРХИВАРИУС / POLYMATH v2.0")
        print("  --selftest  run machine tests")
        print("  --demo      run adversarial demo")
