// aprime-verify checks a DSSE signature under an explicitly supplied public key
// and exact expected payload hash. It never treats this as a verified deployment.
package main

import (
	"context"
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	app "pipeline-tool/internal/aprime/application/signature"
)

func main() { os.Exit(run(context.Background(), os.Args[1:], os.Stdout, os.Stderr)) }

// run is the composition boundary: file paths are explicit, the public key is
// operator-supplied configuration outside the envelope/DB, and stdout is emitted
// only after verification. The caller authenticates this key's purpose/current
// trust separately. Invalid input emits no payload, key bytes or partial success.
func run(ctx context.Context, args []string, out, diagnostic io.Writer) int {
	flags := flag.NewFlagSet("aprime-verify", flag.ContinueOnError)
	flags.SetOutput(diagnostic)
	flags.Usage = func() {
		fmt.Fprintln(diagnostic, "Использование: aprime-verify --envelope FILE --public-key FILE --payload-type TYPE --payload-sha256 sha256:HEX")
		flags.PrintDefaults()
	}
	envelopePath := flags.String("envelope", "", "Файл DSSE envelope")
	publicPath := flags.String("public-key", "", "Закреплённый Ed25519 ключ PUBLIC KEY PEM")
	payloadType := flags.String("payload-type", "", "Ожидаемый тип подписанного payload")
	digest := flags.String("payload-sha256", "", "Внешний ожидаемый digest sha256:… точных байтов payload")
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2
	}
	if flags.NArg() != 0 || *envelopePath == "" || *publicPath == "" || *payloadType == "" || *digest == "" {
		fmt.Fprintln(diagnostic, "Нужны --envelope, --public-key, --payload-type и --payload-sha256.")
		return 2
	}
	envelope, err := readBounded(*envelopePath, app.MaxEnvelopeBytes)
	if err != nil {
		fmt.Fprintln(diagnostic, "Не удалось прочитать допустимый envelope.")
		return 2
	}
	encoded, err := readBounded(*publicPath, 16384)
	if err != nil {
		fmt.Fprintln(diagnostic, "Не удалось прочитать публичный ключ.")
		return 2
	}
	block, rest := pem.Decode(encoded)
	if block == nil || block.Type != "PUBLIC KEY" || len(block.Headers) != 0 || strings.TrimSpace(string(rest)) != "" {
		fmt.Fprintln(diagnostic, "Нужен один Ed25519 PUBLIC KEY PEM.")
		return 2
	}
	parsed, err := x509.ParsePKIXPublicKey(block.Bytes)
	if err != nil {
		fmt.Fprintln(diagnostic, "Некорректный публичный ключ.")
		return 2
	}
	key, ok := parsed.(ed25519.PublicKey)
	if !ok {
		fmt.Fprintln(diagnostic, "Поддерживается только Ed25519.")
		return 2
	}
	service, err := app.New(dsse.Backend{})
	if err != nil {
		fmt.Fprintln(diagnostic, "Ошибка конфигурации проверки.")
		return 2
	}
	verified, err := service.Verify(ctx, envelope, app.Expected{PayloadType: *payloadType, Digest: *digest, PublicKey: key})
	if err != nil {
		fmt.Fprintln(diagnostic, "Проверка подписи или ожидаемых байтов не пройдена.")
		return 1
	}
	// This output is intentionally not an Operation verdict or attestation verdict.
	result := struct {
		Signature   string `json:"signature"`
		PayloadType string `json:"payloadType"`
		Digest      string `json:"payloadSHA256"`
		KeyDigest   string `json:"publicKeySHA256"`
	}{"valid", verified.PayloadType, verified.Digest, verified.PublicKeyDigest}
	if err := json.NewEncoder(out).Encode(result); err != nil {
		fmt.Fprintln(diagnostic, "Не удалось записать результат проверки.")
		return 2
	}
	return 0
}

func readBounded(path string, limit int) ([]byte, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	data, err := io.ReadAll(io.LimitReader(file, int64(limit)+1))
	if err != nil || len(data) > limit {
		return nil, fmt.Errorf("input unavailable or too large")
	}
	return data, nil
}
