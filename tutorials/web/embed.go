// Package web embeds the built Svelte UI. Core file.
package web

import (
	"embed"
	"io/fs"
)

//go:embed all:build
var build embed.FS

func Files() fs.FS {
	sub, err := fs.Sub(build, "build")
	if err != nil {
		panic(err)
	}
	return sub
}
