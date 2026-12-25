// Core file: identical in every app. App code goes in features/.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"os/signal"
	"syscall"

	"app/features"
	"app/internal/core"
	"app/migrations"
	"app/web"
)

// Set with -ldflags -X at build time. version is ctl's image version; commit
// and release come from AppManager's GIT_COMMIT and APP_VERSION build args.
var version, commit, release = "dev", "", ""

const usage = `commands:
  serve                          run the web server (default)
  health                         exit 0 if the running server is healthy
  create-admin USERNAME EMAIL    add an admin and print a set-password link
  backup [-]                     save a copy in DATA_DIR/backups, or write it to stdout
  restore NAME|-                 replace the database from DATA_DIR/backups or stdin (server stopped)
  version                        print the version`

func main() {
	if err := run(os.Args[1:]); err != nil {
		log.Fatal(err)
	}
}

func run(args []string) error {
	if len(args) == 0 {
		args = []string{"serve"}
	}
	switch args[0] {
	case "version":
		fmt.Println(version)
		return nil
	case "health":
		return core.CheckHealth(core.ListenAddr())
	case "serve", "create-admin", "backup", "restore":
	default:
		return fmt.Errorf("unknown command %q\n%s", args[0], usage)
	}

	cfg, err := core.LoadConfig()
	if err != nil {
		return err
	}
	cfg.Build = core.Build{Commit: commit, Release: release}
	if args[0] == "restore" {
		if len(args) != 2 {
			return fmt.Errorf("wrong arguments\n%s", usage)
		}
		return core.Restore(cfg.DataDir, args[1], os.Stdin)
	}
	app, err := core.New(cfg, version, migrations.FS, web.Files(), features.Routes())
	if err != nil {
		return err
	}
	defer app.Close()

	switch {
	case args[0] == "create-admin" && len(args) == 3:
		link, err := app.CreateAdmin(args[1], args[2])
		if err != nil {
			return err
		}
		fmt.Printf("Admin created. Set the password within 24 hours:\n%s\n", link)
		return nil
	case args[0] == "backup" && len(args) == 1:
		name, err := app.Backup()
		if err == nil {
			fmt.Println(name)
		}
		return err
	case args[0] == "backup" && len(args) == 2 && args[1] == "-":
		return app.BackupTo(os.Stdout)
	case args[0] == "serve":
		if err := app.EnsureFirstAdmin(cfg.Admin); err != nil {
			return err
		}
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return app.Serve(ctx)
	}
	return fmt.Errorf("wrong arguments\n%s", usage)
}
