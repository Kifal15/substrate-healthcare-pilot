"""Turn a copy of fabric-samples/test-network into a 4-orderer etcdraft network (Fabric 2.5).

Usage: raft4_patch.py <network-dir>

The stock test network has one Raft orderer, so it cannot survive any orderer failure. The
samples ship crypto material, compose services and join scripts for four orderers (used for
SmartBFT in Fabric 3.x). This patch keeps those four orderers but makes the channel profile an
etcdraft profile with all four as consenters (Raft tolerates 1 crashed orderer of 4), with
Fabric 2.x channel capabilities, and applies the same block-cutting and gateway settings as the
'matched' profile.
"""
import re
import sys

net = sys.argv[1]
cfg = f"{net}/bft-config/configtx.yaml"
s = open(cfg).read()

# Channel capability V3_0 needs Fabric 3.x orderers and peers; use V2_0.
s, n = re.subn(r"(Channel: &ChannelCapabilities\n(?:\s*#.*\n)*)\s*V3_0: true", r"\1    V2_0: true", s)
assert n == 1, ("channel capability", n)

# Matched block cutting (same as the 'matched' profile of the single-orderer network).
s, n1 = re.subn(r"MaxMessageCount: \d+", "MaxMessageCount: 2000", s)
s, n2 = re.subn(r"AbsoluteMaxBytes: \d+ MB", "AbsoluteMaxBytes: 10 MB", s)
s, n3 = re.subn(r"PreferredMaxBytes: \d+ KB", "PreferredMaxBytes: 4096 KB", s)
assert n1 and n2 and n3, (n1, n2, n3)

hosts = [("orderer.example.com", 7050), ("orderer2.example.com", 7052),
         ("orderer3.example.com", 7056), ("orderer4.example.com", 7058)]
cons = "".join(
    f"          - Host: {h}\n            Port: {p}\n"
    f"            ClientTLSCert: ../organizations/ordererOrganizations/example.com/orderers/{h}/tls/server.crt\n"
    f"            ServerTLSCert: ../organizations/ordererOrganizations/example.com/orderers/{h}/tls/server.crt\n"
    for h, p in hosts)
raft = "      OrdererType: etcdraft\n      EtcdRaft:\n        Consenters:\n" + cons
s, n = re.subn(r"      OrdererType: BFT\n.*?(?=    Application:)", raft, s, flags=re.S)
assert n == 1, ("profile", n)
open(cfg, "w").write(s)

comp = f"{net}/compose/compose-bft-test-net.yaml"
c = open(comp).read()
anchor = "      - CORE_PEER_TLS_ENABLED=true\n"
assert c.count(anchor) >= 2, c.count(anchor)
c = c.replace(anchor, anchor + "      - CORE_PEER_LIMITS_CONCURRENCY_GATEWAYSERVICE=5000\n")
open(comp, "w").write(c)
print("raft4 patch applied: 4 etcdraft consenters, V2_0 channel capability, matched block cutting")
