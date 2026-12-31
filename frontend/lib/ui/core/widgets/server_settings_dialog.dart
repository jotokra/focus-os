import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/services/server_config_service.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';

typedef HealthCheckCallback =
    Future<HealthStatus> Function({
      required String baseUrl,
      required bool allowSelfSignedLocalTls,
    });

/// Accessible dialog for configuring the Focus OS server URL and optional
/// native local/private-network self-signed HTTPS trust.
class ServerSettingsDialog extends StatefulWidget {
  const ServerSettingsDialog({
    super.key,
    required this.initialConfig,
    required this.onTestConnection,
  });

  final ServerConfig initialConfig;
  final HealthCheckCallback onTestConnection;

  @override
  State<ServerSettingsDialog> createState() => _ServerSettingsDialogState();
}

class _ServerSettingsDialogState extends State<ServerSettingsDialog> {
  late final TextEditingController _urlController;
  late bool _allowSelfSignedLocalTls;

  String? _urlError;
  bool _isTesting = false;
  String? _testSuccessMessage;
  String? _testErrorMessage;

  @override
  void initState() {
    super.initState();
    _urlController = TextEditingController(text: widget.initialConfig.baseUrl);
    _allowSelfSignedLocalTls = widget.initialConfig.allowSelfSignedLocalTls;
  }

  @override
  void dispose() {
    _urlController.dispose();
    super.dispose();
  }

  String? _validateUrl(String raw) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) {
      return kIsWeb
          ? null
          : 'Enter a valid http:// or https:// server URL.';
    }
    final uri = Uri.tryParse(trimmed);
    if (uri == null ||
        (uri.scheme != 'http' && uri.scheme != 'https') ||
        uri.host.isEmpty) {
      return 'URL must start with http:// or https:// and include a host.';
    }
    return null;
  }

  Future<void> _handleTestConnection() async {
    final url = _urlController.text.trim();
    final err = _validateUrl(url);
    if (err != null) {
      setState(() {
        _urlError = err;
        _testSuccessMessage = null;
        _testErrorMessage = null;
      });
      return;
    }

    setState(() {
      _urlError = null;
      _isTesting = true;
      _testSuccessMessage = null;
      _testErrorMessage = null;
    });

    try {
      final health = await widget.onTestConnection(
        baseUrl: url,
        allowSelfSignedLocalTls: _allowSelfSignedLocalTls,
      );
      if (!mounted) return;
      setState(() {
        _testSuccessMessage =
            'Connected · v${health.version} · ${health.vaultIndexedCount} Vault notes';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _testErrorMessage = 'Connection failed: $e';
      });
    } finally {
      if (mounted) {
        setState(() => _isTesting = false);
      }
    }
  }

  void _handleSave() {
    final url = _urlController.text.trim();
    final err = _validateUrl(url);
    if (err != null) {
      setState(() => _urlError = err);
      return;
    }
    Navigator.of(context).pop(
      widget.initialConfig.copyWith(
        baseUrl: url,
        allowSelfSignedLocalTls: _allowSelfSignedLocalTls,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return AlertDialog(
      title: Semantics(
        header: true,
        child: const Text('Server Connection'),
      ),
      content: SingleChildScrollView(
        child: SizedBox(
          width: 460,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                kIsWeb
                    ? 'Leave blank to use the same origin serving this web app, or enter a custom Focus OS server URL.'
                    : 'Point this native app at your self-hosted Focus OS server over LAN or VPN.',
                style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
              ),
              const SizedBox(height: 16),
              TextField(
                controller: _urlController,
                keyboardType: TextInputType.url,
                textInputAction: TextInputAction.done,
                onChanged: (_) {
                  if (_urlError != null) {
                    setState(() => _urlError = null);
                  }
                },
                onSubmitted: (_) => _handleTestConnection(),
                decoration: InputDecoration(
                  labelText: 'Server URL',
                  hintText: 'https://focus.local or http://127.0.0.1:7892',
                  errorText: _urlError,
                ),
              ),
              if (!kIsWeb) ...[
                const SizedBox(height: 12),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Allow local LAN/VPN self-signed HTTPS'),
                  subtitle: const Text(
                    'Only applies to localhost, .local/.lan, and private LAN/VPN IPs — never public domains.',
                  ),
                  value: _allowSelfSignedLocalTls,
                  onChanged: _isTesting
                      ? null
                      : (v) => setState(() => _allowSelfSignedLocalTls = v),
                ),
              ],
              const SizedBox(height: 14),
              OutlinedButton.icon(
                onPressed: _isTesting ? null : _handleTestConnection,
                icon: _isTesting
                    ? const CalmLoadingIndicator(
                        label: 'Testing server connection',
                        compact: true,
                      )
                    : const Icon(Icons.network_check_rounded, size: 18),
                label: Text(_isTesting ? 'Testing…' : 'Test Connection'),
              ),
              if (_testSuccessMessage != null) ...[
                const SizedBox(height: 12),
                Semantics(
                  container: true,
                  liveRegion: true,
                  child: Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: tokens.successSurface,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: tokens.successAccent),
                    ),
                    child: Row(
                      children: [
                        ExcludeSemantics(
                          child: Icon(
                            Icons.check_circle_outline_rounded,
                            size: 18,
                            color: tokens.successAccent,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _testSuccessMessage!,
                            style: textTheme.bodySmall?.copyWith(
                              color: Theme.of(context).colorScheme.onSurface,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
              if (_testErrorMessage != null) ...[
                const SizedBox(height: 12),
                Semantics(
                  container: true,
                  liveRegion: true,
                  child: Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: tokens.dangerSurface,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: tokens.dangerAccent),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ExcludeSemantics(
                          child: Icon(
                            Icons.error_outline_rounded,
                            size: 18,
                            color: tokens.dangerAccent,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _testErrorMessage!,
                            style: textTheme.bodySmall?.copyWith(
                              color: Theme.of(context).colorScheme.onSurface,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _isTesting ? null : _handleSave,
          child: const Text('Save & Reload'),
        ),
      ],
    );
  }
}
