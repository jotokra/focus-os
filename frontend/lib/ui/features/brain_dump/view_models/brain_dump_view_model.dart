import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';
import 'package:focus_os_app/data/services/speech_service.dart';

/// ViewModel for frictionless Brain Dump capture, dictation, and triage display.
class BrainDumpViewModel extends ChangeNotifier {
  BrainDumpViewModel({
    required this._repository,
    required this._speechService,
    this.onDumpTriaged,
  });

  final FocusRepository _repository;
  final SpeechService _speechService;
  final VoidCallback? onDumpTriaged;

  List<BrainDump> _recentDumps = const [];
  List<BrainDump> get recentDumps => _recentDumps;

  BrainDump? _latestDump;
  BrainDump? get latestDump => _latestDump;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isSubmitting = false;
  bool get isSubmitting => _isSubmitting;

  bool _autoCreateTasks = true;
  bool get autoCreateTasks => _autoCreateTasks;

  bool _saveToVault = true;
  bool get saveToVault => _saveToVault;

  bool _isListening = false;
  bool get isListening => _isListening;

  bool get isVoiceSupported => _speechService.isSupported;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  String? _voiceMessage;
  String? get voiceMessage => _voiceMessage;

  bool _disposed = false;

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  void setAutoCreateTasks(bool value) {
    _autoCreateTasks = value;
    _safeNotify();
  }

  void setSaveToVault(bool value) {
    _saveToVault = value;
    _safeNotify();
  }

  Future<void> loadRecent() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();
    try {
      _recentDumps = await _repository.listBrainDumps();
      if (_latestDump == null && _recentDumps.isNotEmpty) {
        _latestDump = _recentDumps.first;
      }
    } catch (e) {
      _errorMessage = 'Could not load recent brain dumps: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<BrainDump?> submitDump(
    String rawText, {
    String source = 'web',
  }) async {
    final trimmed = rawText.trim();
    if (trimmed.isEmpty) {
      _errorMessage = 'Drop a thought or messy note first — no structure needed.';
      _safeNotify();
      return null;
    }

    stopDictation();
    _isSubmitting = true;
    _errorMessage = null;
    _safeNotify();

    try {
      final result = await _repository.createBrainDump(
        BrainDumpCreateRequest(
          rawText: trimmed,
          source: source,
          autoCreateTasks: _autoCreateTasks,
          saveToVault: _saveToVault,
        ),
      );
      _latestDump = result;
      _recentDumps = [
        result,
        ..._recentDumps.where((item) => item.id != result.id),
      ];
      onDumpTriaged?.call();
      return result;
    } catch (e) {
      _errorMessage = 'Could not triage brain dump: $e';
      return null;
    } finally {
      _isSubmitting = false;
      _safeNotify();
    }
  }

  void toggleDictation({
    required void Function(String transcript) onTranscript,
  }) {
    if (_isListening) {
      stopDictation();
      return;
    }
    _voiceMessage = null;
    if (!_speechService.isSupported) {
      _voiceMessage =
          'Voice dictation needs a browser supporting Web Speech API (Chrome / Safari / Edge).';
      _safeNotify();
      return;
    }

    _isListening = true;
    _voiceMessage = 'Listening… speak freely, tap Stop when ready.';
    _safeNotify();

    _speechService.startListening(
      onResult: (transcript, isFinal) {
        onTranscript(transcript);
        if (isFinal) {
          _voiceMessage = 'Captured voice note.';
          _safeNotify();
        }
      },
      onError: (msg) {
        _isListening = false;
        _voiceMessage = msg;
        _safeNotify();
      },
      onDone: () {
        _isListening = false;
        _safeNotify();
      },
    );
  }

  void stopDictation() {
    if (_isListening) {
      _speechService.stopListening();
      _isListening = false;
      _voiceMessage = null;
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _speechService.dispose();
    super.dispose();
  }
}
