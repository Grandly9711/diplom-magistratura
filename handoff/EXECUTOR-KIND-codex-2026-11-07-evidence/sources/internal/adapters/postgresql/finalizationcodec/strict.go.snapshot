package finalizationcodec

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"reflect"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

// strictDecode closes encoding/json v1's ambiguous-object and replacement
// behavior before materializing DTOs. This internal shape has no maps or optional
// struct fields: every object key must occur exactly once with exact spelling.
func strictDecode(data []byte, out *document) error {
	if !utf8.Valid(data) {
		return fmt.Errorf("invalid UTF-8")
	}
	if err := unicodeEscapes(data); err != nil {
		return err
	}
	d := json.NewDecoder(bytes.NewReader(data))
	d.UseNumber()
	if err := shape(d, reflect.TypeFor[document]()); err != nil {
		return err
	}
	if _, err := d.Token(); err != io.EOF {
		return fmt.Errorf("trailing data")
	}
	return json.Unmarshal(data, out)
}

func shape(d *json.Decoder, typ reflect.Type) error {
	tok, err := d.Token()
	if err != nil {
		return err
	}
	if typ.Kind() == reflect.Pointer {
		if tok == nil {
			return nil
		}
		typ = typ.Elem()
	}
	if typ == reflect.TypeFor[time.Time]() {
		if _, ok := tok.(string); !ok {
			return fmt.Errorf("timestamp must be string")
		}
		return nil
	}
	switch typ.Kind() {
	case reflect.Struct:
		if tok != json.Delim('{') {
			return fmt.Errorf("object required")
		}
		fields, seen := objectFields(typ), make(map[string]bool)
		for d.More() {
			key, err := d.Token()
			if err != nil {
				return err
			}
			name, ok := key.(string)
			field, exists := fields[name]
			if !ok || !exists || seen[name] {
				return fmt.Errorf("unknown or duplicate field")
			}
			seen[name] = true
			if err := shape(d, field); err != nil {
				return err
			}
		}
		if len(seen) != len(fields) {
			return fmt.Errorf("missing field")
		}
		return closing(d, '}')
	case reflect.Slice:
		if tok != json.Delim('[') {
			return fmt.Errorf("array required")
		}
		for d.More() {
			if err := shape(d, typ.Elem()); err != nil {
				return err
			}
		}
		return closing(d, ']')
	case reflect.String:
		if _, ok := tok.(string); !ok {
			return fmt.Errorf("string required")
		}
	case reflect.Bool:
		if _, ok := tok.(bool); !ok {
			return fmt.Errorf("boolean required")
		}
	case reflect.Int, reflect.Int64:
		value, ok := tok.(json.Number)
		if !ok {
			return fmt.Errorf("integer required")
		}
		if _, err := strconv.ParseInt(string(value), 10, typ.Bits()); err != nil {
			return fmt.Errorf("integer out of range or nonintegral encoding")
		}
	default:
		return fmt.Errorf("unsupported document field type")
	}
	return nil
}

func closing(d *json.Decoder, want json.Delim) error {
	tok, err := d.Token()
	if err != nil || tok != want {
		return fmt.Errorf("incomplete value")
	}
	return nil
}

func objectFields(typ reflect.Type) map[string]reflect.Type {
	fields := make(map[string]reflect.Type)
	for i := 0; i < typ.NumField(); i++ {
		f := typ.Field(i)
		name, _, _ := strings.Cut(f.Tag.Get("json"), ",")
		if f.Anonymous && name == "" {
			for n, t := range objectFields(f.Type) {
				fields[n] = t
			}
			continue
		}
		if name == "" {
			name = f.Name
		}
		fields[name] = f.Type
	}
	return fields
}

// unicodeEscapes forbids values JSONB cannot retain and rejects unpaired UTF-16
// escapes before encoding/json could replace them with U+FFFD. Literal U+FFFD,
// paired surrogates, escaped slashes and backslashes remain legal and unchanged.
func unicodeEscapes(data []byte) error {
	for i := 0; i < len(data); i++ {
		if data[i] != '\\' {
			continue
		}
		i++
		if i >= len(data) || data[i] != 'u' {
			continue
		}
		code, err := hex16(data, i+1)
		if err != nil || code == 0 {
			return fmt.Errorf("invalid Unicode escape or NUL")
		}
		i += 4
		if code >= 0xdc00 && code <= 0xdfff {
			return fmt.Errorf("unpaired low surrogate")
		}
		if code >= 0xd800 && code <= 0xdbff {
			if i+6 >= len(data) || data[i+1] != '\\' || data[i+2] != 'u' {
				return fmt.Errorf("unpaired high surrogate")
			}
			low, err := hex16(data, i+3)
			if err != nil || low < 0xdc00 || low > 0xdfff {
				return fmt.Errorf("unpaired high surrogate")
			}
			i += 6
		}
	}
	return nil
}

func hex16(data []byte, start int) (uint64, error) {
	if start+4 > len(data) {
		return 0, io.ErrUnexpectedEOF
	}
	return strconv.ParseUint(string(data[start:start+4]), 16, 16)
}

func sourceStrings(v reflect.Value) error {
	if v.Type() == reflect.TypeFor[time.Time]() {
		return nil
	}
	switch v.Kind() {
	case reflect.String:
		if !utf8.ValidString(v.String()) || strings.ContainsRune(v.String(), 0) {
			return fmt.Errorf("invalid source Unicode or NUL")
		}
	case reflect.Pointer:
		if !v.IsNil() {
			return sourceStrings(v.Elem())
		}
	case reflect.Struct:
		for i := 0; i < v.NumField(); i++ {
			if err := sourceStrings(v.Field(i)); err != nil {
				return err
			}
		}
	case reflect.Slice:
		for i := 0; i < v.Len(); i++ {
			if err := sourceStrings(v.Index(i)); err != nil {
				return err
			}
		}
	}
	return nil
}
