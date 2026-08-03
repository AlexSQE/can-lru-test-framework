import can


def test_virtual_bus_loopback():
    """Smoke test: a frame sent by the TESTER node is received
    by the DUT node on the same virtual bus."""
    with can.Bus(interface="virtual", channel="test") as tester, \
         can.Bus(interface="virtual", channel="test") as dut:

        msg = can.Message(arbitration_id=0x100,
                          data=[1, 2, 3],
                          is_extended_id=False)
        tester.send(msg)

        received = dut.recv(timeout=1.0)
        assert received is not None
        assert received.arbitration_id == 0x100
        assert bytes(received.data) == bytes([1, 2, 3])