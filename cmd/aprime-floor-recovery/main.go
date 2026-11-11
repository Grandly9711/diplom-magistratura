// Command aprime-floor-recovery exports retained public heads or prepares/applies
// a separately authorized quiescent incarnation cutover. Exit 0 is administrative
// only; no path grants CI success. Errors emit no plan/receipt on stdout.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/floorrecovery"
)

func main() {
	if !(len(os.Args) == 3 && os.Args[1] == "export" || len(os.Args) == 4 && (os.Args[1] == "prepare" || os.Args[1] == "install" || os.Args[1] == "confirm")) {
		fmt.Fprintln(os.Stderr, "Использование: aprime-floor-recovery export <floor-config> | prepare|install|confirm <restore-config> <retained-records>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	var err error
	if os.Args[1] == "export" {
		err = floorrecovery.Capture(ctx, os.Args[2], os.Stdout)
	} else {
		err = floorrecovery.Run(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
