import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';
import 'package:focus_os_app/data/services/photo_picker_service.dart';
import 'package:focus_os_app/data/services/url_opener_service.dart';

/// ViewModel managing the Documents Photo Drop-Zone & Scary-Letter Scanner.
class DocumentsViewModel extends ChangeNotifier {
  DocumentsViewModel({
    required this._repository,
    required this._photoPicker,
    required this._urlOpener,
    this.onDocumentsChanged,
  });

  static const List<String> categories = [
    'Auto',
    'Insurance',
    'Tax',
    'Finance',
    'Health',
    'Housing',
    'Utilities',
    'Work',
    'General',
  ];

  final FocusRepository _repository;
  final PhotoPickerService _photoPicker;
  final UrlOpenerService _urlOpener;
  final VoidCallback? onDocumentsChanged;

  List<DocumentItem> _documents = const [];
  List<DocumentItem> get documents => _documents;

  List<PickedPhotoFile> _selectedPhotos = const [];
  List<PickedPhotoFile> get selectedPhotos => _selectedPhotos;

  String _selectedCategory = 'Auto';
  String get selectedCategory => _selectedCategory;

  String _filterCategory = 'All';
  String get filterCategory => _filterCategory;

  bool _bwMode = true;
  bool get bwMode => _bwMode;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isIngesting = false;
  bool get isIngesting => _isIngesting;

  bool _isSyncing = false;
  bool get isSyncing => _isSyncing;

  final Set<String> _busyIds = <String>{};
  bool isDocumentBusy(String id) => _busyIds.contains(id);

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  bool _disposed = false;

  List<String> get availableFilterCategories {
    final seen = <String>{};
    for (final doc in _documents) {
      if (doc.category.isNotEmpty) {
        seen.add(doc.category);
      }
    }
    final sorted = seen.toList()..sort();
    return ['All', ...sorted];
  }

  List<DocumentItem> get filteredDocuments {
    if (_filterCategory == 'All') return _documents;
    return _documents
        .where((d) => d.category == _filterCategory)
        .toList(growable: false);
  }

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  void clearStatus() {
    _statusMessage = null;
    _safeNotify();
  }

  void clearError() {
    _errorMessage = null;
    _safeNotify();
  }

  void setSelectedCategory(String category) {
    if (_selectedCategory == category) return;
    _selectedCategory = category;
    _safeNotify();
  }

  void setFilterCategory(String category) {
    if (_filterCategory == category) return;
    _filterCategory = category;
    _safeNotify();
  }

  void setBwMode(bool value) {
    if (_bwMode == value) return;
    _bwMode = value;
    _safeNotify();
  }

  void removeSelectedPhoto(int index) {
    if (index < 0 || index >= _selectedPhotos.length) return;
    final next = List<PickedPhotoFile>.from(_selectedPhotos)..removeAt(index);
    _selectedPhotos = List<PickedPhotoFile>.unmodifiable(next);
    _safeNotify();
  }

  Future<void> pickPhotos() async {
    _errorMessage = null;
    try {
      final picked = await _photoPicker.pickPhotos();
      if (picked.isEmpty) return;
      _selectedPhotos = List<PickedPhotoFile>.unmodifiable([
        ..._selectedPhotos,
        ...picked,
      ]);
      _statusMessage =
          'Selected ${_selectedPhotos.length} page${_selectedPhotos.length == 1 ? '' : 's'} ready to scan.';
      _safeNotify();
    } catch (e) {
      _errorMessage = 'Could not pick photos: $e';
      _safeNotify();
    }
  }

  Future<void> load() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();
    try {
      _documents = await _repository.fetchDocuments();
    } catch (e) {
      _errorMessage = 'Could not load scanned documents: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<DocumentItem?> ingest({String titleHint = ''}) async {
    if (_selectedPhotos.isEmpty) {
      _errorMessage = 'Pick at least one letter photo before scanning.';
      _safeNotify();
      return null;
    }

    _isIngesting = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final doc = await _repository.ingestDocument(
        files: _selectedPhotos,
        titleHint: titleHint,
        categoryOverride: _selectedCategory == 'Auto'
            ? null
            : _selectedCategory,
        bwMode: _bwMode,
      );
      _documents = [doc, ..._documents.where((d) => d.id != doc.id)];
      _selectedPhotos = const [];
      _statusMessage =
          'Scanned and filed "${doc.title}" (${doc.pageCount} page${doc.pageCount == 1 ? '' : 's'}).';
      onDocumentsChanged?.call();
      return doc;
    } catch (e) {
      _errorMessage = 'Could not process document photos: $e';
      return null;
    } finally {
      _isIngesting = false;
      _safeNotify();
    }
  }

  Future<void> syncInbox() async {
    _isSyncing = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final res = await _repository.syncDocumentsInbox();
      _documents = await _repository.fetchDocuments();
      if (res.processedCount > 0) {
        _statusMessage =
            'Drop-zone sync processed ${res.processedCount} document${res.processedCount == 1 ? '' : 's'}'
            '${res.skippedCount > 0 ? ' (${res.skippedCount} skipped)' : ''}.';
        onDocumentsChanged?.call();
      } else if (res.notes.isNotEmpty) {
        _statusMessage = res.notes.join(' · ');
      } else {
        _statusMessage =
            'Drop-zone inbox is up to date (${res.skippedCount} already filed).';
      }
    } catch (e) {
      _errorMessage = 'Could not sync drop-zone inbox: $e';
    } finally {
      _isSyncing = false;
      _safeNotify();
    }
  }

  Future<void> deleteDocument(DocumentItem doc) async {
    _busyIds.add(doc.id);
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.deleteDocument(doc.id);
      _documents = _documents
          .where((d) => d.id != doc.id)
          .toList(growable: false);
      _statusMessage = 'Removed "${doc.title}" from scanned documents.';
    } catch (e) {
      _errorMessage = 'Could not remove document: $e';
    } finally {
      _busyIds.remove(doc.id);
      _safeNotify();
    }
  }

  Future<void> openPdf(DocumentItem doc) async {
    final target = doc.pdfUrl.isNotEmpty ? doc.pdfUrl : doc.pdfPath;
    final opened = doc.pdfUrl.isNotEmpty
        ? await _urlOpener.openUrl(doc.pdfUrl)
        : false;
    if (!opened) {
      _statusMessage = 'Filed PDF path: $target';
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
