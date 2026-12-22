// Command ci-probe supplies public HTTP fixtures and safe runtime metadata for
// the disposable Jenkins isolation profile. It never prints credential values
// or confers NeGNU SHUE authority; failed/uncertain checks exit nonzero.
package main

import (
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"
)

func inspect() error {
	result := map[string]any{"uid": os.Getuid(), "gid": os.Getgid()}
	forbidden := false
	for _, name := range []string{"KUBECONFIG", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PGPASSWORD", "DATABASE_URL", "VAULT_TOKEN", "BAO_TOKEN", "DOCKER_HOST"} {
		_, present := os.LookupEnv(name)
		result["env_present_"+name] = present
		forbidden = forbidden || present
	}
	for _, path := range []string{"/var/run/secrets/kubernetes.io/serviceaccount/token", "/run/jenkins-bootstrap/password", "/var/jenkins_home", "/var/run/docker.sock", "/run/containerd/containerd.sock"} {
		_, err := os.Stat(path)
		if err != nil && !os.IsNotExist(err) {
			return fmt.Errorf("cannot inspect protected mount")
		}
		present := err == nil
		result["path_present_"+path] = present
		forbidden = forbidden || present
	}
	status, err := os.ReadFile("/proc/self/status")
	if err != nil {
		return err
	}
	capabilitiesKnown := false
	for _, line := range strings.Split(string(status), "\n") {
		if strings.HasPrefix(line, "CapEff:") {
			capabilitiesKnown = true
			value := strings.TrimSpace(strings.TrimPrefix(line, "CapEff:"))
			result["effective_capabilities"] = value
			forbidden = forbidden || value != "0000000000000000"
		}
	}
	if err := json.NewEncoder(os.Stdout).Encode(result); err != nil {
		return err
	}
	if forbidden || !capabilitiesKnown || os.Getuid() != 10001 || os.Getgid() != 10001 {
		return fmt.Errorf("forbidden job credential/mount/privilege")
	}
	return nil
}

func run() error {
	if len(os.Args) == 2 && os.Args[1] == "inspect" {
		return inspect()
	}
	if len(os.Args) == 4 && os.Args[1] == "serve" {
		label := os.Args[3]
		server := &http.Server{Addr: os.Args[2], ReadHeaderTimeout: 3 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]string{"kind": "ci-public-fixture", "version": label})
		})}
		return server.ListenAndServe()
	}
	if (len(os.Args) == 4 || len(os.Args) == 5) && os.Args[1] == "fetch" {
		want, err := strconv.Atoi(os.Args[3])
		if err != nil {
			return err
		}
		trust := &tls.Config{MinVersion: tls.VersionTLS13}
		if len(os.Args) == 5 {
			publicCA, err := os.ReadFile(os.Args[4])
			if err != nil {
				return fmt.Errorf("public fixture CA missing")
			}
			trust.RootCAs = x509.NewCertPool()
			if !trust.RootCAs.AppendCertsFromPEM(publicCA) {
				return fmt.Errorf("public fixture CA invalid")
			}
		}
		client := &http.Client{Timeout: 3 * time.Second, Transport: &http.Transport{Proxy: nil, TLSClientConfig: trust}, CheckRedirect: func(_ *http.Request, _ []*http.Request) error { return http.ErrUseLastResponse }}
		response, err := client.Get(os.Args[2])
		if err != nil {
			return fmt.Errorf("fixture connection failed")
		}
		defer response.Body.Close()
		body, err := io.ReadAll(io.LimitReader(response.Body, 4097))
		healthy := response.StatusCode == want || want == 0 && (response.StatusCode == 200 || response.StatusCode == 401 || response.StatusCode == 403)
		if err != nil || len(body) > 4096 || !healthy {
			return fmt.Errorf("fixture HTTP result mismatch")
		}
		fmt.Printf("fixture HTTP status=%d\n", response.StatusCode)
		return nil
	}
	return fmt.Errorf("usage: ci-probe inspect | serve ADDRESS LABEL | fetch URL STATUS [PUBLIC_CA]")
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
