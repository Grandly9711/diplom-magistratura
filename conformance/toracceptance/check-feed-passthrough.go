// Command check-feed-passthrough checks the Tor publication and run-next
// configs against independently retained workload routing and public TLS files.
// It opens no listener, DNS connection, private key or store on success or error.
package main

import (
	"crypto/x509"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

var snapshotID = regexp.MustCompile(`^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$`)

func routeDigest(origin, socks string) string {
	return outcomecrypto.Digest([]byte("aprime/tor-exit-route/v1\n" + origin + "\n" + socks))
}

func publicTLSFile(directory, path string) ([]byte, error) {
	if filepath.Dir(path) != "/feed" || filepath.Clean(path) != path {
		return nil, fmt.Errorf("TLS public file must be directly in the /feed mount")
	}
	f, err := os.Open(filepath.Join(directory, filepath.Base(path)))
	if err != nil {
		return nil, fmt.Errorf("open public TLS file %q: %w", path, err)
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() == 0 || info.Size() > 65536 {
		return nil, fmt.Errorf("invalid public TLS file %q", path)
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) == 0 || len(data) > 65536 {
		return nil, fmt.Errorf("cannot read bounded public TLS file %q", path)
	}
	return data, nil
}

func certificates(data []byte) ([]*x509.Certificate, error) {
	var chain []*x509.Certificate
	for len(strings.TrimSpace(string(data))) != 0 {
		data = []byte(strings.TrimSpace(string(data)))
		block, remaining := pem.Decode(data)
		if !strings.HasPrefix(string(data), "-----BEGIN CERTIFICATE-----") ||
			block == nil || block.Type != "CERTIFICATE" || len(block.Headers) != 0 {
			return nil, fmt.Errorf("invalid certificate PEM")
		}
		certificate, err := x509.ParseCertificate(block.Bytes)
		if err != nil {
			return nil, err
		}
		chain = append(chain, certificate)
		data = remaining
	}
	if len(chain) == 0 {
		return nil, fmt.Errorf("missing certificate")
	}
	return chain, nil
}

func verifyLeaf(presented, ca []byte, name string, usage x509.ExtKeyUsage) (*x509.Certificate, error) {
	chain, err := certificates(presented)
	if err != nil {
		return nil, err
	}
	leaf := chain[0]
	if leaf.IsCA || !slices.Contains(leaf.ExtKeyUsage, usage) ||
		(name != "" && !slices.Contains(leaf.DNSNames, name)) {
		return nil, fmt.Errorf("leaf requires its explicit TLS usage and exact server SAN")
	}
	cas, err := certificates(ca)
	if err != nil {
		return nil, err
	}
	roots := x509.NewCertPool()
	for _, root := range cas {
		if !root.IsCA {
			return nil, fmt.Errorf("CA bundle contains a leaf")
		}
		roots.AddCert(root)
	}
	intermediates := x509.NewCertPool()
	for _, intermediate := range chain[1:] {
		intermediates.AddCert(intermediate)
	}
	_, err = leaf.Verify(x509.VerifyOptions{DNSName: name, Roots: roots, Intermediates: intermediates,
		KeyUsages: []x509.ExtKeyUsage{usage}})
	return leaf, err
}

func check(feedPath, followPath, workloadOrigin, feedTLS, readerTLS string) error {
	feed, err := delivery.ReadServeConfig(feedPath)
	if err != nil {
		return fmt.Errorf("load feed config: %w", err)
	}
	follow, err := cycle.ReadFollowConfig(followPath)
	if err != nil {
		return fmt.Errorf("load run-next config: %w", err)
	}
	selected := follow.Fetch.Feed
	tor := selected.Tor
	streamID := follow.SnapshotID(outcomecurrent.Outcome)
	if feed.Address != "127.0.0.1" || feed.Port != 8444 || feed.AuthorityPort != 443 ||
		feed.Directory != "/state" || !snapshotID.MatchString(streamID) || streamID != feed.StreamID {
		return fmt.Errorf("feed needs the loopback 8444 backend, authority port 443 and the enrolled /state stream")
	}
	if selected.Profile != plan.TorExitTLS || tor.TLS.ServerName != feed.ServerName {
		return fmt.Errorf("feed and run-next TLS names or transport disagree")
	}
	route, err := torroute.Parse(tor.Endpoint, tor.SOCKSAddress, tor.TLS.ServerName, tor.RouteDigest)
	if err != nil || route.Authority() != feed.ServerName+":443" {
		return fmt.Errorf("run-next requires the exact pinned feed origin on 443")
	}
	workload, err := url.Parse(workloadOrigin)
	if err != nil {
		return fmt.Errorf("invalid retained workload origin")
	}
	if _, err := torroute.Parse(workloadOrigin, tor.SOCKSAddress, workload.Hostname(),
		routeDigest(workloadOrigin, tor.SOCKSAddress)); err != nil || workload.Hostname() == feed.ServerName {
		return fmt.Errorf("feed requires a DNS name distinct from the retained workload origin")
	}
	serverCert, err := publicTLSFile(feedTLS, feed.TLS.CertificateFile)
	if err != nil {
		return err
	}
	clientCA, err := publicTLSFile(feedTLS, feed.TLS.CAFile)
	if err != nil {
		return err
	}
	clientCert, err := publicTLSFile(readerTLS, tor.TLS.CertificateFile)
	if err != nil {
		return err
	}
	serverCA, err := publicTLSFile(readerTLS, tor.TLS.CAFile)
	if err != nil {
		return err
	}
	server, err := verifyLeaf(serverCert, serverCA, feed.ServerName, x509.ExtKeyUsageServerAuth)
	if err != nil {
		return fmt.Errorf("verify feed TLS certificate: %w", err)
	}
	reader, err := verifyLeaf(clientCert, clientCA, "", x509.ExtKeyUsageClientAuth)
	if err != nil {
		return fmt.Errorf("verify reader TLS certificate: %w", err)
	}
	serverSPKI := outcomecrypto.Digest(server.RawSubjectPublicKeyInfo)
	readerSPKI := outcomecrypto.Digest(reader.RawSubjectPublicKeyInfo)
	if serverSPKI != tor.TLS.LeafSPKIDigest || readerSPKI != feed.TLS.ClientSPKIDigest || readerSPKI == serverSPKI ||
		outcomecrypto.Digest(reader.Raw) != tor.CredentialDigest || outcomecrypto.Digest(serverCA) != tor.CADigest {
		return fmt.Errorf("feed and run-next TLS pins disagree with public certificates or CA bytes")
	}
	return nil
}

func main() {
	feed := flag.String("feed", "", "feed.json on the target host")
	follow := flag.String("follow", "", "follow.json from Tor Lab")
	workload := flag.String("workload-origin", "", "independently retained Kubernetes HTTPS origin")
	feedTLS := flag.String("feed-tls-dir", "", "directory with public server certificate and reader CA")
	readerTLS := flag.String("reader-tls-dir", "", "directory with public reader certificate and server CA")
	flag.Parse()
	if flag.NArg() != 0 || *feed == "" || *follow == "" || *workload == "" || *feedTLS == "" || *readerTLS == "" {
		flag.Usage()
		os.Exit(2)
	}
	if err := check(*feed, *follow, *workload, *feedTLS, *readerTLS); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("PASS Tor feed and run-next origin, stream and public TLS pins")
}
