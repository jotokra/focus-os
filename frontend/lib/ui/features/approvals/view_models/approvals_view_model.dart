import 'package:flutter/foundation.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';

/// ViewModel managing the A4 Human-in-the-Loop Approval Queue.
class ApprovalsViewModel extends ChangeNotifier {
  ApprovalsViewModel({
    required this._repository,
    this.onPendingCountChanged,
  });

  final FocusRepository _repository;
  final void Function(int pendingCount)? onPendingCountChanged;

  List<ApprovalItem> _items = const [];
  List<ApprovalItem> get items => _items;

  String _filter = 'pending';
  String get filter => _filter;

  bool _isLoading = false;
  bool get isLoading => _isLoading;

  final Set<String> _busyIds = <String>{};
  bool isItemBusy(String id) => _busyIds.contains(id);

  String? _errorMessage;
  String? get errorMessage => _errorMessage;

  String? _statusMessage;
  String? get statusMessage => _statusMessage;

  bool _disposed = false;

  int get pendingCount => _items.where((i) => i.isPending).length;

  List<ApprovalItem> get filteredItems {
    if (_filter == 'pending') {
      return _items.where((i) => i.isPending).toList(growable: false);
    }
    return _items;
  }

  void _safeNotify() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  void setFilter(String value) {
    if (_filter == value) return;
    _filter = value;
    _safeNotify();
  }

  Future<void> load() async {
    _isLoading = true;
    _errorMessage = null;
    _safeNotify();

    try {
      _items = await _repository.listApprovals();
      onPendingCountChanged?.call(pendingCount);
    } catch (e) {
      _errorMessage = 'Could not load approval queue: $e';
    } finally {
      _isLoading = false;
      _safeNotify();
    }
  }

  Future<void> decide(
    ApprovalItem item, {
    required String decision,
    String notes = '',
  }) async {
    _busyIds.add(item.id);
    _errorMessage = null;
    _safeNotify();

    try {
      final updated = await _repository.decideApproval(
        item.id,
        ApprovalDecisionRequest(decision: decision, notes: notes.trim()),
      );
      _items = _items
          .map((existing) => existing.id == updated.id ? updated : existing)
          .toList(growable: false);
      onPendingCountChanged?.call(pendingCount);
      _statusMessage = decision == 'approved'
          ? 'Approved "${item.title}".'
          : 'Rejected "${item.title}" — nothing executed.';
    } catch (e) {
      _errorMessage = 'Could not submit decision: $e';
    } finally {
      _busyIds.remove(item.id);
      _safeNotify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
