import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';
import 'package:focus_os_app/data/services/photo_picker_service.dart';
import 'package:focus_os_app/data/services/url_opener_service.dart';

/// ViewModel for the eBay Photo Drop-Zone & Before/After A4 Approval Queue.
class EbayViewModel extends ChangeNotifier {
  EbayViewModel({
    required this._repository,
    required this._photoPicker,
    required this._urlOpener,
    this.onApprovalsChanged,
  });

  static const List<({String id, String label})> conditionOptions = [
    (id: 'USED_EXCELLENT', label: 'Like New'),
    (id: 'USED_GOOD', label: 'Good'),
    (id: 'USED_ACCEPTABLE', label: 'Fair'),
    (id: 'FOR_PARTS', label: 'Parts'),
  ];

  final FocusRepository _repository;
  final PhotoPickerService _photoPicker;
  final UrlOpenerService _urlOpener;
  final VoidCallback? onApprovalsChanged;

  List<ResaleListingItem> _listings = const [];
  List<ResaleListingItem> get listings => _listings;

  List<PickedPhotoFile> _selectedPhotos = const [];
  List<PickedPhotoFile> get selectedPhotos => _selectedPhotos;

  String _selectedCondition = 'USED_GOOD';
  String get selectedCondition => _selectedCondition;

  String _selectedFormat = 'AUCTION';
  String get selectedFormat => _selectedFormat;

  String _filter = 'pending';
  String get filter => _filter;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  bool _isIngesting = false;
  bool get isIngesting => _isIngesting;

  bool _isSyncing = false;
  bool get isSyncing => _isSyncing;

  final Set<String> _busyIds = <String>{};
  bool isItemBusy(String id) => _busyIds.contains(id);

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  bool _disposed = false;

  int get pendingCount => _listings.where((l) => l.isPending).length;

  int get publishedOrDraftCount =>
      _listings.where((l) => l.isPublishedOrDraft).length;

  List<ResaleListingItem> get filteredListings {
    switch (_filter) {
      case 'pending':
        return _listings.where((l) => l.isPending).toList(growable: false);
      case 'published_drafts':
        return _listings
            .where((l) => l.isPublishedOrDraft)
            .toList(growable: false);
      default:
        return _listings;
    }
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

  void setCondition(String condition) {
    if (_selectedCondition == condition) return;
    _selectedCondition = condition;
    _safeNotify();
  }

  void setFormat(String format) {
    if (_selectedFormat == format) return;
    _selectedFormat = format;
    _safeNotify();
  }

  void setFilter(String filter) {
    if (_filter == filter) return;
    _filter = filter;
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
          'Selected ${_selectedPhotos.length} item photo${_selectedPhotos.length == 1 ? '' : 's'} ready to polish.';
      _safeNotify();
    } catch (e) {
      _errorMessage = 'Could not pick item photos: $e';
      _safeNotify();
    }
  }

  Future<void> load() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();
    try {
      _listings = await _repository.fetchEbayListings();
    } catch (e) {
      _errorMessage = 'Could not load eBay queue: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<ResaleListingItem?> ingest({
    String itemHint = '',
    double? suggestedPrice,
  }) async {
    if (_selectedPhotos.isEmpty) {
      _errorMessage = 'Pick at least one item photo before drafting.';
      _safeNotify();
      return null;
    }

    _isIngesting = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final created = await _repository.ingestEbayPhotos(
        files: _selectedPhotos,
        itemHint: itemHint,
        condition: _selectedCondition,
        listingFormat: _selectedFormat,
        suggestedPrice: suggestedPrice,
      );
      _listings = [created, ..._listings.where((l) => l.id != created.id)];
      _selectedPhotos = const [];
      _filter = 'pending';
      _statusMessage =
          'Polished photos and drafted "${created.title}" — ready for your A4 review.';
      onApprovalsChanged?.call();
      return created;
    } catch (e) {
      _errorMessage = 'Could not polish and draft listing: $e';
      return null;
    } finally {
      _isIngesting = false;
      _safeNotify();
    }
  }

  Future<void> approvePublish(
    ResaleListingItem listing, {
    required String mode,
    String notes = '',
    ResaleListingUpdateRequest? edits,
  }) async {
    _busyIds.add(listing.id);
    _errorMessage = null;
    _safeNotify();
    try {
      final updated = await _repository.approvePublishEbayListing(
        listing.id,
        ResalePublishRequest(mode: mode, notes: notes.trim(), edits: edits),
      );
      _listings = _listings
          .map((item) => item.id == updated.id ? updated : item)
          .toList(growable: false);
      onApprovalsChanged?.call();
      if (updated.status == 'published') {
        _statusMessage = 'Published "${updated.title}" to ${updated.marketplace}.';
      } else if (updated.status == 'draft_saved') {
        _statusMessage = 'Saved "${updated.title}" as an eBay draft.';
      } else if (updated.publishError.isNotEmpty) {
        _errorMessage = updated.publishError;
      } else {
        _statusMessage = 'Updated "${updated.title}" (${updated.status}).';
      }
    } catch (e) {
      _errorMessage = 'Could not publish "${listing.title}": $e';
    } finally {
      _busyIds.remove(listing.id);
      _safeNotify();
    }
  }

  Future<void> reject(
    ResaleListingItem listing, {
    String notes = '',
  }) async {
    _busyIds.add(listing.id);
    _errorMessage = null;
    _safeNotify();
    try {
      final updated = await _repository.rejectEbayListing(
        listing.id,
        notes: notes.trim(),
      );
      _listings = _listings
          .map((item) => item.id == updated.id ? updated : item)
          .toList(growable: false);
      onApprovalsChanged?.call();
      _statusMessage = 'Rejected "${updated.title}" — nothing published.';
    } catch (e) {
      _errorMessage = 'Could not reject "${listing.title}": $e';
    } finally {
      _busyIds.remove(listing.id);
      _safeNotify();
    }
  }

  Future<void> syncInbox() async {
    _isSyncing = true;
    _errorMessage = null;
    _safeNotify();
    try {
      final result = await _repository.syncEbayInbox();
      _listings = await _repository.fetchEbayListings();
      if (result.processedCount > 0) {
        _statusMessage =
            'Inbox-eBay sync drafted ${result.processedCount} listing${result.processedCount == 1 ? '' : 's'}'
            '${result.skippedCount > 0 ? ' (${result.skippedCount} skipped)' : ''}.';
        onApprovalsChanged?.call();
      } else if (result.notes.isNotEmpty) {
        _statusMessage = result.notes.join(' · ');
      } else {
        _statusMessage =
            'Inbox-eBay is up to date (${result.skippedCount} already processed).';
      }
    } catch (e) {
      _errorMessage = 'Could not sync Inbox-eBay: $e';
    } finally {
      _isSyncing = false;
      _safeNotify();
    }
  }

  Future<void> deleteListing(ResaleListingItem listing) async {
    _busyIds.add(listing.id);
    _errorMessage = null;
    _safeNotify();
    try {
      await _repository.deleteEbayListing(listing.id);
      _listings = _listings
          .where((item) => item.id != listing.id)
          .toList(growable: false);
      onApprovalsChanged?.call();
      _statusMessage = 'Removed "${listing.title}" from eBay queue.';
    } catch (e) {
      _errorMessage = 'Could not remove "${listing.title}": $e';
    } finally {
      _busyIds.remove(listing.id);
      _safeNotify();
    }
  }

  Future<void> openEbayUrl(ResaleListingItem listing) async {
    final url = listing.ebayListingUrl;
    if (url == null || url.isEmpty) return;
    final opened = await _urlOpener.openUrl(url);
    if (!opened) {
      _statusMessage = 'eBay listing URL: $url';
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
