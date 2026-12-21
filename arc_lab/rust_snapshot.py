"""File policy for the scoped Rust CLI snapshot backend."""
ENTRYPOINT = "src/main.rs"
LIBRARY = "src/lib.rs"
EDITABLE = (ENTRYPOINT, LIBRARY)
ARTIFACTS = tuple((path,) for path in EDITABLE)
