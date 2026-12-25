// Package migrations holds the app's SQL in sql/, named NNNN_name.sql and
// applied in number order. AppManager reads the same folder (migrations.dir).
package migrations

import (
	"embed"
	"io/fs"
)

//go:embed sql/*.sql
var all embed.FS

// FS is the sql/ folder, with the files at its top level.
var FS, _ = fs.Sub(all, "sql")
