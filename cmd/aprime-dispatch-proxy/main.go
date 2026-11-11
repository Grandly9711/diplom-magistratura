// Command aprime-dispatch-proxy owns one protected Kubernetes Create. The
// separately provisioned operator enrols work and supplies all credentials.
package main

import (
	"context"
	"fmt"
	"os"

	"pipeline-tool/internal/aprime/bootstrap/executor"
)

func main() {
	var err error
	switch {
	case len(os.Args) == 3 && os.Args[1] == "describe-work":
		err = executor.DescribeProxyWork(os.Args[2], os.Stdout)
	case len(os.Args) == 4 && os.Args[1] == "run":
		result, runError := executor.RunProxy(context.Background(), os.Args[2], os.Args[3])
		err = runError
		if outputError := executor.WriteResult(os.Stdout, result); outputError != nil {
			err = outputError
		}
	default:
		fmt.Fprintln(os.Stderr, "Использование: aprime-dispatch-proxy describe-work <request.json> | run <trusted-config.json> <request.json>")
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
