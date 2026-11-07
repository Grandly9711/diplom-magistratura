package observation

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

// Structural fixtures use inert paths: parsing must decide authority without
// opening a key, certificate, network connection or ambient configuration.
const configFixture = `{
  "Purpose": "witness",
  "Scope": {"StoreID":"store", "ClusterID":"cluster", "Namespace":"scope-a", "Deployment":"app", "Container":"app", "EndpointDigest":"endpoint", "LeafSPKIDigest":"pin"},
  "TrustFile":"/explicit/trust", "TrustDigest":"bundle", "RootPublicKey":"/explicit/root",
  "Database":{"Address":"127.0.0.1", "Port":5432, "Name":"owned", "User":"witness", "TLS":{"CAFile":"/db/ca", "CertificateFile":"/db/cert", "KeyFile":"/db/key", "ServerName":"db.test", "LeafSPKIDigest":"db-pin"}},
  "Kubernetes":{"Endpoint":"https://127.0.0.1:6443", "TLS":{"CAFile":"/api/ca", "CertificateFile":"/api/cert", "KeyFile":"/api/key", "ServerName":"api.test", "LeafSPKIDigest":"api-pin"}},
  "WitnessPrivateKey":"/explicit/signing-key"
}`

func configFile(t *testing.T, data string) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "config.json")
	if err := os.WriteFile(path, []byte(data), 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestConfigPreservesExplicitAuthority(t *testing.T) {
	var expected Config
	if err := json.Unmarshal([]byte(configFixture), &expected); err != nil {
		t.Fatal(err)
	}
	got, err := readConfig(configFile(t, configFixture))
	if err != nil || !reflect.DeepEqual(got, expected) {
		t.Fatalf("explicit configuration changed: %+v %v", got, err)
	}
	// Omission remains legal for role-specific settings. Configuration validation
	// later in Run still requires the complete authority for the selected role.
	controller := `{"Purpose":"controller", "Database":{"User":"checker"}}`
	got, err = readConfig(configFile(t, controller))
	if err != nil || got.Purpose != "controller" || got.Database.User != "checker" || got.WitnessPrivateKey != "" || got.Kubernetes.Endpoint != "" {
		t.Fatalf("omitted credentials acquired authority: %+v %v", got, err)
	}
	// JSON escapes are unambiguous when they decode to the exact field name.
	got, err = readConfig(configFile(t, strings.Replace(configFixture, `"Purpose"`, `"\u0050urpose"`, 1)))
	if err != nil || !reflect.DeepEqual(got, expected) {
		t.Fatalf("exact escaped field rejected: %+v %v", got, err)
	}
}

func TestConfigRejectsAmbiguousAuthority(t *testing.T) {
	cases := map[string]string{
		"duplicate purpose":  strings.Replace(configFixture, `"Purpose": "witness"`, `"Purpose":"controller", "Purpose":"witness"`, 1),
		"escaped duplicate":  strings.Replace(configFixture, `"Purpose": "witness"`, `"Purpose":"controller", "\u0050urpose":"witness"`, 1),
		"case alias":         strings.Replace(configFixture, `"Purpose"`, `"purpose"`, 1),
		"unicode alias":      strings.Replace(configFixture, `"Scope"`, `"ſcope"`, 1),
		"duplicate scope":    strings.Replace(configFixture, `"Namespace":"scope-a"`, `"Namespace":"scope-b", "Namespace":"scope-a"`, 1),
		"duplicate database": strings.Replace(configFixture, `"Database":`, `"Database":{"User":"other"}, "Database":`, 1),
		"duplicate login":    strings.Replace(configFixture, `"User":"witness"`, `"User":"other", "User":"witness"`, 1),
		"tls alias":          strings.Replace(configFixture, `"ServerName":"db.test"`, `"servername":"db.test"`, 1),
		"duplicate api pin":  strings.Replace(configFixture, `"LeafSPKIDigest":"api-pin"`, `"LeafSPKIDigest":"other", "LeafSPKIDigest":"api-pin"`, 1),
		"null credentials":   strings.Replace(configFixture, `"WitnessPrivateKey":"/explicit/signing-key"`, `"WitnessPrivateKey":null`, 1),
		"null object":        `{"Purpose":"controller", "Kubernetes":null}`,
		"invalid utf8":       strings.Replace(configFixture, "scope-a", "scope-\xff", 1),
	}
	for name, data := range cases {
		t.Run(name, func(t *testing.T) {
			got, err := readConfig(configFile(t, data))
			if !errors.Is(err, errConfig) || !reflect.DeepEqual(got, Config{}) {
				t.Fatalf("ambiguous authority accepted: %+v %v", got, err)
			}
		})
	}
}

func TestConfigRejectsMalformedInput(t *testing.T) {
	for name, data := range map[string]string{
		"root null": "null", "root array": "[]", "empty": "", "truncated": "{",
		"trailing": configFixture + `{}`, "unknown": `{"Purpose":"controller", "Extra":"value"}`,
		"unknown nested":    `{"Database":{"TLS":{"Extra":"value"}}}`,
		"wrong object type": `{"Database":[]}`, "wrong scalar type": `{"Database":{"User":{}}}`,
		"port overflow": `{"Database":{"Port":65536}}`, "port fraction": `{"Database":{"Port":1.5}}`,
		"oversize": strings.Repeat(" ", 65537),
	} {
		t.Run(name, func(t *testing.T) {
			got, err := readConfig(configFile(t, data))
			if !errors.Is(err, errConfig) || !reflect.DeepEqual(got, Config{}) {
				t.Fatalf("malformed configuration accepted: %+v %v", got, err)
			}
		})
	}
}
