//! The characters the mod can offer: the `.character` files in `Custom Characters` beside this DLL,
//! which the VicePeds loader adds to the game when it starts. Only each file's description is read.

use std::io::Read;
use std::path::Path;

/// A character of the folder: its id (small letters, digits and `_`), its name, its model's key.
#[derive(Debug, PartialEq)]
pub struct Found {
    pub id: String,
    pub name: String,
    pub key: u64,
}

/// The game's 64-bit hash of a name: the low half of MurmurHash3 x64_128, as in VicePeds' hashes.py.
pub fn name64(name: &str) -> u64 {
    const C1: u64 = 0x87c3_7b91_1142_53d5;
    const C2: u64 = 0x4cf5_ad43_2745_937f;
    fn mix(mut k: u64) -> u64 {
        k ^= k >> 33;
        k = k.wrapping_mul(0xff51_afd7_ed55_8ccd);
        k ^= k >> 33;
        k = k.wrapping_mul(0xc4ce_b9fe_1a85_ec53);
        k ^ (k >> 33)
    }
    let word = |b: &[u8]| b.iter().rev().fold(0u64, |w, x| (w << 8) | u64::from(*x));
    let one = |k: u64| k.wrapping_mul(C1).rotate_left(31).wrapping_mul(C2);
    let two = |k: u64| k.wrapping_mul(C2).rotate_left(33).wrapping_mul(C1);
    let d = name.to_lowercase().into_bytes();
    let (mut h1, mut h2) = (0u64, 0u64);
    let mut blocks = d.chunks_exact(16);
    for b in &mut blocks {
        h1 ^= one(word(&b[..8]));
        h1 = h1.rotate_left(27).wrapping_add(h2).wrapping_mul(5).wrapping_add(0x52dc_e729);
        h2 ^= two(word(&b[8..]));
        h2 = h2.rotate_left(31).wrapping_add(h1).wrapping_mul(5).wrapping_add(0x3849_5ab5);
    }
    let t = blocks.remainder();
    h2 ^= two(word(t.get(8..).unwrap_or(&[])));
    h1 ^= one(word(&t[..t.len().min(8)]));
    h1 ^= d.len() as u64;
    h2 ^= d.len() as u64;
    h1 = h1.wrapping_add(h2);
    h2 = h2.wrapping_add(h1);
    mix(h1).wrapping_add(mix(h2))
}

/// The text of `"key": "..."` in a description that Python's json.dumps wrote.
fn text_of(json: &str, key: &str) -> Option<String> {
    let rest = json.split_once(&format!("\"{key}\": \""))?.1;
    let (mut out, mut chars) = (String::new(), rest.chars());
    loop {
        match chars.next()? {
            '"' => return Some(out),
            '\\' => out.push(chars.next().filter(|c| matches!(c, '"' | '\\' | '/'))?),
            c => out.push(c),
        }
    }
}

/// What a `.character` file says it is; `None` when it is not one.
fn describe(mut file: impl Read) -> Option<Found> {
    let mut head = [0u8; 16];
    file.read_exact(&mut head).ok()?;
    if &head[..8] != b"GTA6CHAR" {
        return None;
    }
    let length = u32::from_le_bytes([head[12], head[13], head[14], head[15]]);
    if length > 1 << 20 {
        return None;
    }
    let mut json = vec![0u8; length as usize];
    file.read_exact(&mut json).ok()?;
    let json = String::from_utf8(json).ok()?;
    let id = text_of(&json, "id")?;
    if id.is_empty() || !id.bytes().all(|c| matches!(c, b'a'..=b'z' | b'0'..=b'9' | b'_')) {
        return None;
    }
    let name = text_of(&json, "name").filter(|n| !n.trim().is_empty()).unwrap_or_else(|| id.clone());
    let key = name64(&format!("csw_{id}_10"));
    Some(Found { id, name, key })
}

/// Everyone in the folder, by name; of two files with one id, the first by file name counts.
pub fn read(folder: &Path) -> Vec<Found> {
    let mut files: Vec<_> = std::fs::read_dir(folder)
        .into_iter()
        .flatten()
        .filter_map(|e| Some(e.ok()?.path()))
        .filter(|p| p.extension().is_some_and(|x| x.eq_ignore_ascii_case("character")))
        .collect();
    files.sort();
    let mut all: Vec<Found> = Vec::new();
    for f in files.iter().filter_map(|p| describe(std::fs::File::open(p).ok()?)) {
        if all.iter().all(|a| a.id != f.id) {
            all.push(f);
        }
    }
    all.sort_by_key(|f| f.name.to_lowercase());
    all
}

#[cfg(test)]
mod tests {
    use super::*;

    fn file(json: &str) -> Vec<u8> {
        [b"GTA6CHAR\x01\0\0\0".as_slice(), &(json.len() as u32).to_le_bytes(), json.as_bytes(), b"model"].concat()
    }

    #[test]
    fn keys_are_the_games() {
        // Pekora's as her build printed it, and as her swap worked in the game.
        assert_eq!(name64("csw_pekora_10"), 0x0ae0_2fc7_c6c9_ee5d);
        // The Pippas', as VicePeds' make.py printed them.
        assert_eq!(name64("csw_pippa_10"), 0xc040_ad76_875d_00a0);
        assert_eq!(name64("csw_pippa_nurse_10"), 0xe29a_2ee5_1c70_7031);
        assert_eq!(name64("csw_pippa_barrage_10"), 0xdeb6_619f_6180_087b);
        assert_eq!(name64("csw_pippa_sweater_10"), 0xdb39_7dde_fb5a_1e69);
        // The leads' own, known from the game: longer than one block.
        assert_eq!([name64("player_story000_00"), name64("player_story000_01")], crate::settings::LEAD_KEYS);
    }

    #[test]
    fn a_description_is_read() {
        let got = describe(file(r#"{"id": "pippa_nurse", "name": "Pippa \"Nurse\"", "parts": {}}"#).as_slice()).unwrap();
        assert_eq!((got.id.as_str(), got.name.as_str(), got.key), ("pippa_nurse", "Pippa \"Nurse\"", name64("csw_pippa_nurse_10")));
    }

    /// The files as they are installed: `PEKORA_LOVE_FOLDER=<mods\Custom Characters> cargo test -- --ignored`.
    #[test]
    #[ignore]
    fn the_installed_ones_are_read() {
        let found = read(Path::new(&std::env::var("PEKORA_LOVE_FOLDER").expect("PEKORA_LOVE_FOLDER")));
        for one in &found {
            println!("{:016x} {} ({})", one.key, one.name, one.id);
            assert_eq!(one.key, name64(&format!("csw_{}_10", one.id)));
        }
        assert!(!found.is_empty());
    }

    #[test]
    fn other_files_are_not_characters() {
        assert_eq!(describe(b"nothing".as_slice()), None);
        assert_eq!(describe(b"GTA6CHAR\x01\0\0\0\xff\xff\xff\xff".as_slice()), None);
        assert_eq!(describe(file(r#"{"id": "../x", "name": "X"}"#).as_slice()), None);
        assert_eq!(describe(file(r#"{"name": "X"}"#).as_slice()), None);
    }
}
