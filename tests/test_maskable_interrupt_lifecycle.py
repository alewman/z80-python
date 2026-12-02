# SPDX-License-Identifier: MIT
"""Lifecycle tests for host-requested Z80 maskable interrupts."""

import pytest
from conftest import MemoryCPU


def test_reset_clears_i_and_r_as_the_manual_says() -> None:
    # Zilog UM0080, "RESET": it "clears the Program Counter and registers I and
    # R". MAME 0.285's z80.cpp does the same. A board's sound driver reading R
    # after a reset sees it (Sonic 3's, on the Mega Drive).
    cpu = MemoryCPU()
    cpu.i, cpu.r, cpu.sp, cpu.wz = 0x8F, 0x5A, 0x4000, 0x1234
    cpu.request_reset()

    assert cpu.step() == 3
    assert (cpu.i, cpu.r, cpu.pc) == (0, 0, 0)
    # Unchanged, as the interrupt-lifecycle document says: the host owns the rest.
    assert (cpu.sp, cpu.wz) == (0x4000, 0x1234)


def test_reset_has_priority_reinitializes_interrupt_execution_state_and_stays_asserted() -> None:
    cpu = MemoryCPU()
    cpu.pc, cpu.sp, cpu.im, cpu.iff1, cpu.iff2, cpu.halted = 0x1234, 0x4000, 2, True, True, True
    cpu.request_non_maskable_interrupt()
    cpu.request_maskable_interrupt()
    cpu.request_reset()

    assert cpu.step() == 3
    assert (cpu.pc, cpu.sp, cpu.im, cpu.iff1, cpu.iff2, cpu.halted) == (
        0,
        0x4000,
        0,
        False,
        False,
        False,
    )
    pending_requests = (
        cpu.reset_pending,
        cpu.non_maskable_interrupt_pending,
        cpu.maskable_interrupt_pending,
    )
    assert pending_requests == (
        True,
        True,
        True,
    )
    assert cpu.step() == 3


def test_releasing_reset_resumes_instruction_execution_from_zero() -> None:
    cpu = MemoryCPU()
    cpu.pc = 0x1234
    cpu.memory[0] = 0x00  # NOP
    cpu.request_reset()

    assert cpu.step() == 3
    cpu.clear_reset()

    assert cpu.reset_pending is False
    assert cpu.step() == 4
    assert cpu.pc == 1


def test_im1_interrupt_pushes_instruction_boundary_and_clears_flip_flops() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.iff1, cpu.iff2, cpu.pc, cpu.sp, cpu.r = 1, True, True, 0x1234, 0x4000, 0x7E
    cpu.request_maskable_interrupt()

    assert cpu.step() == 13
    assert (cpu.pc, cpu.sp, cpu.read_byte(0x3FFE), cpu.read_byte(0x3FFF)) == (
        0x0038,
        0x3FFE,
        0x34,
        0x12,
    )
    assert (cpu.iff1, cpu.iff2, cpu.maskable_interrupt_pending, cpu.halted, cpu.r) == (
        False,
        False,
        False,
        False,
        0x7F,
    )


def test_ei_defers_a_pending_interrupt_until_one_following_instruction_completes() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.sp = 1, 0x4000
    cpu.memory[:2] = bytes((0xFB, 0x00))  # EI; NOP
    cpu.request_maskable_interrupt()

    assert cpu.step() == 4  # EI
    assert (cpu.pc, cpu.iff1, cpu.maskable_interrupt_pending) == (1, True, True)
    assert cpu.step() == 4  # required post-EI instruction
    assert cpu.pc == 2
    assert cpu.step() == 13  # interrupt boundary after NOP
    assert (cpu.pc, cpu.sp) == (0x0038, 0x3FFE)


def test_di_masks_a_pending_interrupt_until_ei_delay_has_elapsed() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.sp = 1, 0x4000
    cpu.memory[:3] = bytes((0xF3, 0xFB, 0x00))  # DI; EI; NOP
    cpu.request_maskable_interrupt()

    assert (cpu.step(), cpu.step(), cpu.step()) == (4, 4, 4)
    assert (cpu.pc, cpu.maskable_interrupt_pending) == (3, True)
    assert cpu.step() == 13
    assert cpu.pc == 0x0038


def test_ei_after_ei_defers_the_interrupt_until_after_the_following_instruction() -> None:
    # Young, The Undocumented Z80 Documented, 5.5: "Directly after an EI or DI
    # instruction, interrupts aren't accepted." So the second EI re-arms the delay:
    # the request is taken after the NOP, not directly after the second EI.
    cpu = MemoryCPU()
    cpu.im, cpu.sp = 1, 0x4000
    cpu.memory[:3] = bytes((0xFB, 0xFB, 0x00))  # EI; EI; NOP
    cpu.request_maskable_interrupt()

    assert (cpu.step(), cpu.step()) == (4, 4)
    assert (cpu.pc, cpu.capture_state().ei_delay) == (2, 1)
    assert cpu.step() == 4  # the NOP runs; no interrupt directly after the second EI
    assert cpu.pc == 3
    assert cpu.step() == 13
    assert cpu.pc == 0x0038


def test_a_chain_of_eis_holds_the_interrupt_off_until_the_instruction_after_the_last() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.sp = 1, 0x4000
    cpu.memory[:4] = bytes((0xFB, 0xFB, 0xFB, 0x00))  # EI; EI; EI; NOP
    cpu.request_maskable_interrupt()

    assert [cpu.step() for _ in range(4)] == [4, 4, 4, 4]
    assert (cpu.pc, cpu.maskable_interrupt_pending) == (4, True)
    assert cpu.step() == 13
    assert cpu.pc == 0x0038


def test_di_directly_after_ei_leaves_a_valid_capturable_state() -> None:
    # EI; DI once left the delay counter at -1, which CPUState rejects, so
    # capture_state() raised until the next EI or RESET.
    cpu = MemoryCPU()
    cpu.im, cpu.sp = 1, 0x4000
    cpu.memory[:3] = bytes((0xFB, 0xF3, 0x00))  # EI; DI; NOP
    cpu.request_maskable_interrupt()

    assert [cpu.step() for _ in range(3)] == [4, 4, 4]
    state = cpu.capture_state()
    assert (state.pc, state.ei_delay, state.iff1, state.iff2) == (3, 0, False, False)
    assert cpu.maskable_interrupt_pending is True


def test_halt_idles_until_accepted_interrupt_wakes_the_cpu() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.iff1, cpu.iff2, cpu.sp = 1, True, True, 0x4000
    cpu.memory[0] = 0x76  # HALT

    assert cpu.step() == 4
    assert (cpu.pc, cpu.halted, cpu.r) == (1, True, 1)
    assert cpu.step() == 4
    assert (cpu.pc, cpu.halted, cpu.r) == (1, True, 2)

    cpu.request_maskable_interrupt()
    assert cpu.step() == 13
    assert (cpu.pc, cpu.sp, cpu.halted, cpu.r) == (0x0038, 0x3FFE, False, 3)
    assert (cpu.read_byte(0x3FFE), cpu.read_byte(0x3FFF)) == (1, 0)


def test_im2_uses_i_register_and_device_vector_byte() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.i, cpu.iff1, cpu.iff2, cpu.pc, cpu.sp = 2, 0x80, True, True, 0x1234, 0x4000
    cpu.memory[0x80FE:0x8100] = bytes((0x78, 0x56))
    cpu.request_maskable_interrupt(0xFE)

    assert cpu.step() == 19
    assert (cpu.pc, cpu.wz, cpu.sp) == (0x5678, 0x5678, 0x3FFE)


def test_im0_accepts_device_rst_opcode_only() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.iff1, cpu.iff2, cpu.pc, cpu.sp = 0, True, True, 0x1234, 0x4000
    cpu.request_maskable_interrupt(0xEF)  # RST 28h

    assert cpu.step() == 13
    assert (cpu.pc, cpu.wz) == (0x0028, 0x0028)

    cpu = MemoryCPU()
    cpu.im, cpu.iff1 = 0, True
    cpu.request_maskable_interrupt(0x00)
    with pytest.raises(NotImplementedError, match="RST opcodes"):
        cpu.step()
    assert cpu.maskable_interrupt_pending is True


def test_interrupt_request_validates_and_can_be_cleared() -> None:
    cpu = MemoryCPU()
    with pytest.raises(ValueError, match=r"0x00\.\.0xFF"):
        cpu.request_maskable_interrupt(0x100)

    cpu.request_maskable_interrupt()
    cpu.clear_maskable_interrupt()
    assert cpu.maskable_interrupt_pending is False


def test_nmi_ignores_masks_preserves_iff1_in_iff2_and_enters_0066() -> None:
    cpu = MemoryCPU()
    cpu.pc, cpu.sp, cpu.r, cpu.iff1, cpu.iff2 = 0x1234, 0x4000, 0x7E, True, False
    cpu.request_non_maskable_interrupt()

    assert cpu.step() == 11
    assert (cpu.pc, cpu.sp, cpu.read_byte(0x3FFE), cpu.read_byte(0x3FFF)) == (
        0x0066,
        0x3FFE,
        0x34,
        0x12,
    )
    assert (cpu.iff1, cpu.iff2, cpu.non_maskable_interrupt_pending, cpu.r) == (
        False,
        True,
        False,
        0x7F,
    )


def test_nmi_wakes_halt_and_has_priority_over_maskable_interrupts() -> None:
    cpu = MemoryCPU()
    cpu.im, cpu.pc, cpu.sp, cpu.iff1, cpu.iff2 = 1, 0, 0x4000, True, True
    cpu.memory[0] = 0x76  # HALT

    assert cpu.step() == 4
    cpu.request_maskable_interrupt()
    cpu.request_non_maskable_interrupt()

    assert cpu.step() == 11
    assert (cpu.pc, cpu.halted, cpu.maskable_interrupt_pending) == (0x0066, False, True)


def test_pending_nmi_can_be_cleared_before_its_instruction_boundary() -> None:
    cpu = MemoryCPU()
    cpu.request_non_maskable_interrupt()
    cpu.clear_non_maskable_interrupt()

    assert cpu.non_maskable_interrupt_pending is False
    assert cpu.step() == 4
