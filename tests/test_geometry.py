from __future__ import annotations

from fds_mcp.geometry import (
    Box,
    build_domain,
    is_plane,
    mult_offsets,
    normalise_box,
    plane_area,
)
from fds_mcp.parser import parse_text


def test_normalise_box_orders_pairs() -> None:
    assert normalise_box([1, 0, 2, -1, 0, 0]) == (0, 1, -1, 2, 0, 0)


def test_plane_detection_and_area() -> None:
    plane: Box = (0, 2, 0, 3, 1, 1)
    assert is_plane(plane)
    assert plane_area(plane) == 6
    assert not is_plane((0, 1, 0, 1, 0, 1))
    assert not is_plane((0, 0, 0, 0, 0, 1))
    assert plane_area((0, 0, 0, 0, 0, 1)) == 0


def test_mult_grid_copies() -> None:
    (mult,) = parse_text("&MULT ID='m', DX=1., DY=2., I_UPPER=1, J_UPPER=2 /")
    offsets = mult_offsets(mult)
    assert len(offsets) == 6
    assert (1.0, 1.0, 4.0, 4.0, 0.0, 0.0) in offsets


def test_mult_skip_and_sequential() -> None:
    (skipping,) = parse_text(
        "&MULT ID='m', DX=1., I_UPPER=3, I_LOWER_SKIP=1, I_UPPER_SKIP=2 /"
    )
    assert [offset[0] for offset in mult_offsets(skipping)] == [0.0, 3.0]
    (sequential,) = parse_text("&MULT ID='s', DXB=1,1,0,0,0.5,0.5, N_UPPER=2 /")
    assert mult_offsets(sequential)[2] == (2.0, 2.0, 0.0, 0.0, 1.0, 1.0)


def test_domain_with_mult_mesh() -> None:
    records = parse_text(
        "&MULT ID='m', DX=1., DZ=1., I_UPPER=1, K_UPPER=1 /\n"
        "&MESH IJK=10,10,20, XB=0,1,0,1,0,1, MULT_ID='m' /\n"
        "&MESH IJK=5,5,5, XB=5,6,5,6,5,6 /\n"
    )
    domain = build_domain(records)
    assert len(domain.meshes) == 5
    assert domain.cell_count == 4 * 2000 + 125
    assert domain.bounding_box == (0, 6, 0, 6, 0, 6)
    assert domain.meshes[0].cell_size == (0.1, 0.1, 0.05)
    assert domain.contains_point((1.5, 0.5, 1.5))
    assert not domain.contains_point((3, 3, 3))
    assert domain.contains_box((0, 2, 0, 1, 0, 2))
    assert not domain.contains_box((0, 3, 0, 1, 0, 1))
    assert domain.overlaps((2, 3, 0, 1, 0, 1))
    assert not domain.overlaps((2.1, 3, 0, 1, 0, 1))


def test_domain_notes() -> None:
    records = parse_text(
        "&MESH IJK=10,10,10, XB=0,1,0,1,0,1, MULT_ID='missing' /\n"
        "&MESH XB=0,1,0,1,0,1 /\n"
        "&TRNX IDERIV=0, CC=0.5, PC=0.3, MESH_NUMBER=1 /\n"
    )
    domain = build_domain(records)
    assert len(domain.meshes) == 1
    assert len(domain.notes) == 3


def test_process_loads_one_process_per_mesh_by_default() -> None:
    domain = build_domain(
        parse_text(
            "&MESH IJK=10,10,10, XB=0,1,0,1,0,1 /\n"
            "&MESH IJK=20,10,10, XB=1,2,0,1,0,1, MPI_PROCESS=1 /\n"
        )
    )
    assert [cells for cells, _ in domain.process_loads()] == [2000, 1000]


def test_process_loads_group_by_mpi_process_with_mult_copies() -> None:
    domain = build_domain(
        parse_text(
            "&MULT ID='row', DX=1, I_UPPER=2 /\n"
            "&MESH IJK=10,10,10, XB=0,1,0,1,0,1, MULT_ID='row', MPI_PROCESS=0 /\n"
            "&MESH IJK=10,10,10, XB=0,1,1,2,0,1, MPI_PROCESS=1 /\n"
        )
    )
    loads = domain.process_loads()
    assert [(cells, len(meshes)) for cells, meshes in loads] == [(3000, 3), (1000, 1)]
    assert {mesh.mpi_process for mesh in loads[0][1]} == {0}
