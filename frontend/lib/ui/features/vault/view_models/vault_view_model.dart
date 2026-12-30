import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';

/// ViewModel for searching, reading, appending, and reindexing `~/Vault/`.
class VaultViewModel extends ChangeNotifier {
  VaultViewModel({required this._repository});

  final FocusRepository _repository;

  String _query = '';
  String get query => _query;

  String _mode = 'hybrid';
  String get mode => _mode;

  VaultSearchResponse? _searchResponse;
  VaultSearchResponse? get searchResponse => _searchResponse;

  VaultNote? _selectedNote;
  VaultNote? get selectedNote => _selectedNote;

  VaultIndexStats? _lastIndexStats;
  VaultIndexStats? get lastIndexStats => _lastIndexStats;

  bool _isSearching = false;
  bool get isSearching => _isSearching;

  bool _isLoadingNote = false;
  bool get isLoadingNote => _isLoadingNote;

  bool _isReindexing = false;
  bool get isReindexing => _isReindexing;

  bool _isAppending = false;
  bool get isAppending => _isAppending;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  bool _disposed = false;

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  Future<void> initialize() async {
    await search('');
  }

  Future<void> setMode(String newMode) async {
    if (_mode == newMode) return;
    _mode = newMode;
    _safeNotify();
    await search(_query);
  }

  Future<void> search(String query) async {
    _query = query.trim();
    _isSearching = true;
    _errorMessage = null;
    _safeNotify();

    try {
      _searchResponse = await _repository.searchVault(
        query: _query,
        mode: _mode,
        limit: 15,
      );
    } catch (e) {
      _errorMessage = 'Vault search failed: $e';
    } finally {
      _isSearching = false;
      _safeNotify();
    }
  }

  Future<void> openNote(String relPath) async {
    _isLoadingNote = true;
    _errorMessage = null;
    _safeNotify();
    try {
      _selectedNote = await _repository.fetchVaultNote(relPath);
    } catch (e) {
      _errorMessage = 'Could not open "$relPath": $e';
    } finally {
      _isLoadingNote = false;
      _safeNotify();
    }
  }

  void closeNote() {
    _selectedNote = null;
    _safeNotify();
  }

  Future<bool> appendToNote({
    required String relPath,
    required String markdown,
    String? heading,
  }) async {
    if (markdown.trim().isEmpty) return false;
    _isAppending = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final updated = await _repository.appendVaultNote(
        VaultAppendRequest(
          relPath: relPath,
          markdown: markdown.trim(),
          heading: heading,
        ),
      );
      _selectedNote = updated;
      _statusMessage = 'Appended note to ${updated.relPath}.';
      return true;
    } catch (e) {
      _errorMessage = 'Could not append to note: $e';
      return false;
    } finally {
      _isAppending = false;
      _safeNotify();
    }
  }

  Future<void> reindex() async {
    _isReindexing = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final stats = await _repository.reindexVault();
      _lastIndexStats = stats;
      _statusMessage =
          'Indexed ${stats.indexedCount} notes (${stats.updatedCount} updated) in ${stats.durationMs.toStringAsFixed(0)} ms.';
      await search(_query);
    } catch (e) {
      _errorMessage = 'Reindex failed: $e';
    } finally {
      _isReindexing = false;
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
