// Command aprime-secureworkload-status publishes one independently registered
// historical outcome with a dedicated Kubernetes status identity.
package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/netip"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/secureworkload"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

const profileVersion = "aprime-secureworkload-status/v1"

var errProfile = errors.New("SecureWorkload status API profile rejected")

// profile is provisioned by the operator outside the candidate directory. It
// binds the physical cluster to an API endpoint and a particular writer leaf.
type profile struct {
	Version, ClusterIdentity, APIGroup, APIAddress string
	RegistrationDigest, CADigest, CredentialDigest string
	TLS                                            securetls.Options
}

func readRegular(path string, limit int64) ([]byte, error) {
	data, err := secureprofile.Read(path, limit)
	if err != nil {
		return nil, errProfile
	}
	return data, nil
}

func readProfile(path string) (profile, error) {
	const limit = 16 << 10
	b, err := readRegular(path, limit)
	var p profile
	if err != nil || strictjson.Decode(b, &p, limit) != nil || p.Version != profileVersion {
		return profile{}, errProfile
	}
	return p, nil
}

// writerTLS compares the pinned CA and writer leaf with the bytes actually
// used for mTLS. Credential files may rotate between separate invocations.
func (p profile) writerTLS() (*tls.Config, error) {
	identity, err := secureprofile.Client(p.TLS, p.CADigest, p.CredentialDigest, time.Now())
	if err != nil {
		return nil, errProfile
	}
	return identity, nil
}

func publish(ctx context.Context, profilePath, directory string, out io.Writer) error {
	p, err := readProfile(profilePath)
	if err != nil {
		return err
	}
	address, err := netip.ParseAddrPort(p.APIAddress)
	if err != nil {
		return errProfile
	}
	publication, err := public.OpenRegistration(directory, p.RegistrationDigest)
	if err != nil {
		return err
	}
	if publication.Target().ClusterIdentity != p.ClusterIdentity {
		return errProfile
	}
	identity, err := p.writerTLS()
	if err != nil {
		return err
	}
	receipt, err := secureworkload.PublishOnce(ctx, publication, p.ClusterIdentity, p.APIGroup, address, identity)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(receipt)
}

func run(args []string, out, diagnostic io.Writer) int {
	if len(args) != 3 || args[0] != "run-once" {
		fmt.Fprintln(diagnostic, "Использование: aprime-secureworkload-status run-once API_PROFILE PUBLICATION_DIR")
		return 2
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := publish(ctx, args[1], args[2], out); err != nil {
		fmt.Fprintln(diagnostic, err)
		return 1
	}
	return 0
}

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }
