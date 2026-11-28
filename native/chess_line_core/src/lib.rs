//! Small, versioned native components used by the Python terminal application.

#![deny(unsafe_op_in_unsafe_fn)]

const ABI_VERSION: u32 = 1;

/// Generate a Chess960 back rank using the standard Scharnagl numbering.
pub fn chess960_rank(position: u32) -> Option<[u8; 8]> {
    if position >= 960 {
        return None;
    }
    let mut number = position as usize;
    let mut rank = [0_u8; 8];
    rank[(number % 4) * 2 + 1] = b'B';
    number /= 4;
    rank[(number % 4) * 2] = b'B';
    number /= 4;

    let free = free_squares(&rank);
    rank[free[number % 6]] = b'Q';
    number /= 6;

    const KNIGHT_PAIRS: [(usize, usize); 10] = [
        (0, 1),
        (0, 2),
        (0, 3),
        (0, 4),
        (1, 2),
        (1, 3),
        (1, 4),
        (2, 3),
        (2, 4),
        (3, 4),
    ];
    let free = free_squares(&rank);
    let (first, second) = KNIGHT_PAIRS[number];
    rank[free[first]] = b'N';
    rank[free[second]] = b'N';

    for (square, piece) in free_squares(&rank).iter().zip(b"RKR") {
        rank[*square] = *piece;
    }
    Some(rank)
}

fn free_squares(rank: &[u8; 8]) -> Vec<usize> {
    rank.iter()
        .enumerate()
        .filter_map(|(square, piece)| (*piece == 0).then_some(square))
        .collect()
}

/// The C ABI version implemented by this library.
#[no_mangle]
pub extern "C" fn chess_line_native_abi() -> u32 {
    ABI_VERSION
}

/// Write eight uppercase ASCII piece symbols into the caller's output buffer.
/// Returns 0 on success, -1 for an invalid index, or -2 for an invalid buffer.
///
/// # Safety
/// If `output` is non-null and `capacity` is at least eight, the caller must
/// provide a writable buffer containing at least eight bytes.
#[no_mangle]
pub unsafe extern "C" fn chess_line_chess960_rank(
    position: u32,
    output: *mut u8,
    capacity: usize,
) -> i32 {
    let Some(rank) = chess960_rank(position) else {
        return -1;
    };
    if output.is_null() || capacity < rank.len() {
        return -2;
    }
    unsafe {
        std::ptr::copy_nonoverlapping(rank.as_ptr(), output, rank.len());
    }
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[test]
    fn known_scharnagl_positions() {
        assert_eq!(chess960_rank(0), Some(*b"BBQNNRKR"));
        assert_eq!(chess960_rank(518), Some(*b"RNBQKBNR"));
        assert_eq!(chess960_rank(959), Some(*b"RKRNNQBB"));
    }

    #[test]
    fn all_positions_are_unique_and_obey_the_setup_rules() {
        let mut positions = HashSet::new();
        for index in 0..960 {
            let rank = chess960_rank(index).unwrap();
            assert!(positions.insert(rank));
            let bishops: Vec<_> = rank
                .iter()
                .enumerate()
                .filter_map(|(i, piece)| (*piece == b'B').then_some(i))
                .collect();
            assert_eq!(bishops.len(), 2);
            assert_ne!(bishops[0] % 2, bishops[1] % 2);
            let rooks: Vec<_> = rank
                .iter()
                .enumerate()
                .filter_map(|(i, piece)| (*piece == b'R').then_some(i))
                .collect();
            let king = rank.iter().position(|piece| *piece == b'K').unwrap();
            assert!(rooks[0] < king && king < rooks[1]);
            assert_eq!(rank.iter().filter(|piece| **piece == b'N').count(), 2);
            assert_eq!(rank.iter().filter(|piece| **piece == b'Q').count(), 1);
        }
        assert_eq!(positions.len(), 960);
    }

    #[test]
    fn invalid_indices_are_rejected() {
        assert_eq!(chess960_rank(960), None);
        assert_eq!(chess960_rank(u32::MAX), None);
    }

    #[test]
    fn c_abi_writes_only_the_rank() {
        let mut output = [b'!'; 10];
        assert_eq!(
            unsafe { chess_line_chess960_rank(518, output.as_mut_ptr(), output.len()) },
            0
        );
        assert_eq!(&output[..8], b"RNBQKBNR");
        assert_eq!(&output[8..], b"!!");
        assert_eq!(chess_line_native_abi(), 1);
    }

    #[test]
    fn c_abi_rejects_invalid_buffers_without_writing() {
        let mut output = [b'!'; 8];
        assert_eq!(
            unsafe { chess_line_chess960_rank(0, output.as_mut_ptr(), 7) },
            -2
        );
        assert_eq!(output, [b'!'; 8]);
        assert_eq!(
            unsafe { chess_line_chess960_rank(0, std::ptr::null_mut(), 8) },
            -2
        );
        assert_eq!(
            unsafe { chess_line_chess960_rank(960, output.as_mut_ptr(), 8) },
            -1
        );
        assert_eq!(output, [b'!'; 8]);
    }
}
