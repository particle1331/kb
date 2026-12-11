.PHONY: opencode-sbx

OPENCODE_SANDBOX ?= opencode-atlas

opencode-sbx:
	sbx run -e OPENCODE_CLI_CONFIG_CONTENT='{"keybinds":{"input.select.all":"ctrl+shift+a","input.select.line.home":"none"}}' $(OPENCODE_SANDBOX) .
