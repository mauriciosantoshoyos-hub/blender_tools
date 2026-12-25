// Package content holds the lesson seed: one JSON file per subject in
// subjects/, the pictures they show (figures/), the visual catalog
// (visuals.json), the list of everything in Blender (parts.json) and the
// format guide (FORMAT.md). The server copies the subjects into SQLite (see
// features/seed.go); after that the database is the source of truth.
package content

import (
	"embed"
	"io/fs"
)

// files is read-only: embed.FS has no way to change its contents. Hidden
// files (editor lock files such as .#math.json) are left out on purpose.
//
//go:embed subjects figures visuals.json parts.json FORMAT.md
var files embed.FS

// Subjects returns the subjects/ folder, with the <id>.json files at its top
// level. Files that do not end in .json are to be ignored by readers.
func Subjects() fs.FS {
	sub, err := fs.Sub(files, "subjects")
	if err != nil {
		panic(err) // impossible: the directive above embeds subjects/
	}
	return sub
}

// Visuals returns visuals.json, the catalog of visuals a lesson may use and
// the props each one takes.
func Visuals() []byte { return mustRead("visuals.json") }

// Figures returns the figures/ folder: the pictures lessons show, as <name>.webp.
func Figures() fs.FS {
	sub, err := fs.Sub(files, "figures")
	if err != nil {
		panic(err) // impossible: the directive above embeds figures/
	}
	return sub
}

// Parts returns parts.json, the list of everything in Blender with the lesson
// that explains each thing.
func Parts() []byte { return mustRead("parts.json") }

// Format returns FORMAT.md, the lesson format guide for people and assistants.
func Format() []byte { return mustRead("FORMAT.md") }

// mustRead returns the embedded file name. A missing file is a build bug, as
// the embed directive names every file this package reads.
func mustRead(name string) []byte {
	b, err := files.ReadFile(name)
	if err != nil {
		panic(err)
	}
	return b
}
