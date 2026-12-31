"""Record every connection someone tries to open to this host, and how it answered.

It shares the host's network but runs in its own container, so somebody who
breaks into the host cannot see it or switch it off. Only the first packets of
each connection are read, never their contents.
"""
import socket
import struct

from ship import ship

SYN, RST, ACK = 0x02, 0x04, 0x10
INCOMING, OUTGOING = 0, 4
EVERYTHING, IPV4 = 0x0003, 0x0800  # asking for IPv4 alone would leave out the replies

sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(EVERYTHING))
waiting: dict[tuple, bool] = {}
while True:
    packet, (interface, protocol, direction, *_rest) = sock.recvfrom(128)
    header = (packet[0] & 15) * 4
    if interface == "lo" or protocol != IPV4 or packet[9] != socket.IPPROTO_TCP or len(packet) < header + 14:
        continue
    source, target = socket.inet_ntoa(packet[12:16]), socket.inet_ntoa(packet[16:20])
    source_port, target_port = struct.unpack_from("!HH", packet, header)
    flags = packet[header + 13]
    if direction == INCOMING and flags & (SYN | ACK) == SYN:
        waiting[source, source_port, target_port] = True
    elif direction == OUTGOING and waiting.pop((target, target_port, source_port), False):
        ship("network", src_ip=target, src_port=target_port, dst_ip=source, dst_port=source_port,
             state="refused" if flags & RST else "open")
