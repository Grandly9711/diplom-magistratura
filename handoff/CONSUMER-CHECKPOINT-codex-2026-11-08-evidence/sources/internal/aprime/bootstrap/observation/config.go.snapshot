package observation

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"reflect"
	"unicode/utf8"

	"pipeline-tool/internal/aprime/adapters/securetls"
	obs "pipeline-tool/internal/aprime/application/observation"
)

// Config is operator-controlled process configuration. Each process receives
// its own DB certificate; only Witness configuration carries a signing key and
// Kubernetes credentials. A challenge cannot alter any of these capabilities.
type Config struct {
	Purpose                               string
	Scope                                 obs.Scope
	TrustFile, TrustDigest, RootPublicKey string
	Database                              struct {
		Address    string
		Port       uint16
		Name, User string
		TLS        securetls.Options
	}
	Kubernetes struct {
		Endpoint string
		TLS      securetls.Options
	}
	WitnessPrivateKey string
}

var errConfig = errors.New("конфигурация ObservationWitness отклонена")

// readConfig admits one bounded configuration before Run opens credentials or
// connections. Field names must be exact and unique at every nesting level;
// omission is allowed, but explicit null cannot silently erase authority.
func readConfig(path string) (Config, error) {
	var cfg Config
	f, err := os.Open(path)
	if err != nil {
		return cfg, errConfig
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > 65536 {
		return cfg, errConfig
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 || !utf8.Valid(data) {
		return cfg, errConfig
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	if decodeConfigObject(decoder, reflect.ValueOf(&cfg).Elem()) != nil || decoder.Decode(new(any)) != io.EOF {
		return Config{}, errConfig
	}
	return cfg, nil
}

// decodeConfigObject follows only Config's struct fields, so nesting is bounded
// by that schema. encoding/json's case folding and duplicate-key merging must
// not select credentials, scope or TLS pins. Scalar decoding retains Go's type
// and integer-range checks. On any refusal readConfig discards the whole value.
func decodeConfigObject(decoder *json.Decoder, dst reflect.Value) error {
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return errConfig
	}
	seen := make(map[string]bool)
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok || seen[key] {
			return errConfig
		}
		seen[key] = true
		field := dst.FieldByName(key)
		if !field.IsValid() || !field.CanAddr() || !field.CanSet() {
			return errConfig
		}
		if field.Kind() == reflect.Struct {
			if err := decodeConfigObject(decoder, field); err != nil {
				return err
			}
			continue
		}
		var raw json.RawMessage
		if decoder.Decode(&raw) != nil || bytes.Equal(raw, []byte("null")) || json.Unmarshal(raw, field.Addr().Interface()) != nil {
			return errConfig
		}
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return errConfig
	}
	return nil
}
