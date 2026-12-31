import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import '../view_models/ebay_view_model.dart';

class EbayScreen extends StatefulWidget {
  const EbayScreen({super.key, required this.viewModel});

  final EbayViewModel viewModel;

  @override
  State<EbayScreen> createState() => _EbayScreenState();
}

class _EbayScreenState extends State<EbayScreen> {
  final TextEditingController _hintController = TextEditingController();

  @override
  void dispose() {
    _hintController.dispose();
    super.dispose();
  }

  Future<void> _handleIngest() async {
    final created = await widget.viewModel.ingest(
      itemHint: _hintController.text,
    );
    if (created != null && mounted) {
      _hintController.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    final vm = widget.viewModel;
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return ListenableBuilder(
      listenable: vm,
      builder: (context, _) {
        final items = vm.filteredListings;

        return RefreshIndicator(
          onRefresh: vm.load,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  alignment: WrapAlignment.spaceBetween,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Semantics(
                          header: true,
                          child: Text(
                            'eBay Photo Drop-Zone',
                            style: textTheme.headlineMedium,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Deterministic photo polish (original flaws preserved) and 1-tap A4 approval before anything publishes.',
                          style: textTheme.bodySmall?.copyWith(
                            color: tokens.mutedText,
                          ),
                        ),
                      ],
                    ),
                    IconButton(
                      tooltip: 'Refresh eBay queue',
                      onPressed: vm.load,
                      icon: const Icon(Icons.refresh_rounded),
                    ),
                  ],
                ),
                if (vm.errorMessage != null) ...[
                  const SizedBox(height: 14),
                  _EbayBanner(
                    message: vm.errorMessage!,
                    background: tokens.dangerSurface,
                    accent: tokens.dangerAccent,
                    icon: Icons.error_outline_rounded,
                    onDismiss: vm.clearError,
                  ),
                ],
                if (vm.statusMessage != null) ...[
                  const SizedBox(height: 14),
                  _EbayBanner(
                    message: vm.statusMessage!,
                    background: tokens.successSurface,
                    accent: tokens.successAccent,
                    icon: Icons.check_circle_outline_rounded,
                    onDismiss: vm.clearStatus,
                  ),
                ],
                const SizedBox(height: 20),
                FocusTraversalGroup(
                  child: _EbayCaptureCard(
                    viewModel: vm,
                    hintController: _hintController,
                    onIngest: _handleIngest,
                  ),
                ),
                const SizedBox(height: 28),
                FocusTraversalGroup(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 12,
                        runSpacing: 10,
                        alignment: WrapAlignment.spaceBetween,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Semantics(
                            header: true,
                            child: Text(
                              'Before / After A4 Queue',
                              semanticsLabel:
                                  'Before and After A4 Approval Queue',
                              style: textTheme.titleLarge,
                            ),
                          ),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: [
                              ChoiceChip(
                                label: Text('Pending (${vm.pendingCount})'),
                                selected: vm.filter == 'pending',
                                onSelected: (_) => vm.setFilter('pending'),
                              ),
                              ChoiceChip(
                                label: Text('All (${vm.listings.length})'),
                                selected: vm.filter == 'all',
                                onSelected: (_) => vm.setFilter('all'),
                              ),
                              ChoiceChip(
                                label: Text(
                                  'Published / Drafts (${vm.publishedOrDraftCount})',
                                ),
                                selected: vm.filter == 'published_drafts',
                                onSelected: (_) =>
                                    vm.setFilter('published_drafts'),
                              ),
                            ],
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),
                      if (vm.isLoading && vm.listings.isEmpty)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 48),
                          child: Center(
                            child: CalmLoadingIndicator(
                              label: 'Loading eBay listings',
                            ),
                          ),
                        )
                      else if (items.isEmpty)
                        CalmCard(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'No eBay drafts in this view.',
                                style: textTheme.titleMedium,
                              ),
                              const SizedBox(height: 6),
                              Text(
                                'Pick photos of an item above or tap Sync Inbox-eBay to generate a calm A4 draft.',
                                style: textTheme.bodySmall,
                              ),
                            ],
                          ),
                        )
                      else
                        Column(
                          children: [
                            for (var i = 0; i < items.length; i++) ...[
                              _EbayListingCard(
                                key: ValueKey(items[i].id),
                                listing: items[i],
                                isBusy: vm.isItemBusy(items[i].id),
                                onApprovePublish: (mode, notes, edits) =>
                                    vm.approvePublish(
                                      items[i],
                                      mode: mode,
                                      notes: notes,
                                      edits: edits,
                                    ),
                                onReject: (notes) =>
                                    vm.reject(items[i], notes: notes),
                                onOpenEbay: () => vm.openEbayUrl(items[i]),
                                onDelete: () => vm.deleteListing(items[i]),
                              ),
                              if (i < items.length - 1)
                                const SizedBox(height: 16),
                            ],
                          ],
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _EbayBanner extends StatelessWidget {
  const _EbayBanner({
    required this.message,
    required this.background,
    required this.accent,
    required this.icon,
    required this.onDismiss,
  });

  final String message;
  final Color background;
  final Color accent;
  final IconData icon;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      container: true,
      liveRegion: true,
      child: CalmCard(
        backgroundColor: background,
        borderColor: accent,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(icon, color: accent, size: 20)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                message,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
            IconButton(
              tooltip: 'Dismiss message',
              onPressed: onDismiss,
              icon: Icon(Icons.close_rounded, size: 18, color: accent),
            ),
          ],
        ),
      ),
    );
  }
}

class _EbayCaptureCard extends StatelessWidget {
  const _EbayCaptureCard({
    required this.viewModel,
    required this.hintController,
    required this.onIngest,
  });

  final EbayViewModel viewModel;
  final TextEditingController hintController;
  final VoidCallback onIngest;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final tokens = context.focusColors;

    return CalmCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Semantics(
            header: true,
            child: Text('Polish & Draft a Listing', style: textTheme.titleLarge),
          ),
          const SizedBox(height: 6),
          Text(
            'Photos receive honest lighting & framing polish only — never generative redraws.',
            style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              OutlinedButton.icon(
                onPressed: viewModel.isIngesting ? null : viewModel.pickPhotos,
                icon: const Icon(Icons.add_a_photo_outlined, size: 18),
                label: const Text('Pick Item Photos'),
              ),
              if (viewModel.selectedPhotos.isNotEmpty)
                Text(
                  '${viewModel.selectedPhotos.length} photo${viewModel.selectedPhotos.length == 1 ? '' : 's'} queued',
                  style: textTheme.bodySmall,
                ),
            ],
          ),
          if (viewModel.selectedPhotos.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (var i = 0; i < viewModel.selectedPhotos.length; i++)
                  InputChip(
                    avatar: const ExcludeSemantics(
                      child: Icon(Icons.image_outlined, size: 16),
                    ),
                    label: Text(viewModel.selectedPhotos[i].name),
                    deleteButtonTooltipMessage:
                        'Remove ${viewModel.selectedPhotos[i].name}',
                    onDeleted: viewModel.isIngesting
                        ? null
                        : () => viewModel.removeSelectedPhoto(i),
                  ),
              ],
            ),
          ],
          const SizedBox(height: 16),
          TextField(
            controller: hintController,
            textInputAction: TextInputAction.done,
            decoration: const InputDecoration(
              labelText: 'Item hint / brand & model (optional)',
              hintText: 'e.g., Mechanical keyboard with USB-C cable',
            ),
          ),
          const SizedBox(height: 14),
          Text('Condition', style: textTheme.labelLarge),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final option in EbayViewModel.conditionOptions)
                ChoiceChip(
                  label: Text(option.label),
                  selected: viewModel.selectedCondition == option.id,
                  onSelected: viewModel.isIngesting
                      ? null
                      : (_) => viewModel.setCondition(option.id),
                ),
            ],
          ),
          const SizedBox(height: 14),
          Text('Listing Format', style: textTheme.labelLarge),
          const SizedBox(height: 8),
          SegmentedButton<String>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment<String>(
                value: 'AUCTION',
                label: Text('Auction'),
              ),
              ButtonSegment<String>(
                value: 'FIXED_PRICE',
                label: Text('Buy It Now'),
              ),
            ],
            selected: {viewModel.selectedFormat},
            onSelectionChanged: viewModel.isIngesting
                ? null
                : (values) {
                    if (values.isNotEmpty) {
                      viewModel.setFormat(values.first);
                    }
                  },
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              FilledButton.icon(
                onPressed:
                    (viewModel.isIngesting || viewModel.selectedPhotos.isEmpty)
                    ? null
                    : onIngest,
                icon: viewModel.isIngesting
                    ? const CalmLoadingIndicator(
                        label: 'Polishing item photos',
                        compact: true,
                      )
                    : const Icon(Icons.auto_fix_high_rounded, size: 18),
                label: Text(
                  viewModel.isIngesting
                      ? 'Polishing…'
                      : 'Polish & Draft Listing',
                ),
              ),
              OutlinedButton.icon(
                onPressed: viewModel.isSyncing ? null : viewModel.syncInbox,
                icon: viewModel.isSyncing
                    ? const CalmLoadingIndicator(
                        label: 'Syncing Inbox-eBay',
                        compact: true,
                      )
                    : const Icon(Icons.sync_rounded, size: 18),
                label: Text(
                  viewModel.isSyncing ? 'Syncing…' : 'Sync Inbox-eBay',
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _EbayListingCard extends StatefulWidget {
  const _EbayListingCard({
    super.key,
    required this.listing,
    required this.isBusy,
    required this.onApprovePublish,
    required this.onReject,
    required this.onOpenEbay,
    required this.onDelete,
  });

  final ResaleListingItem listing;
  final bool isBusy;
  final void Function(
    String mode,
    String notes,
    ResaleListingUpdateRequest edits,
  )
  onApprovePublish;
  final ValueChanged<String> onReject;
  final VoidCallback onOpenEbay;
  final VoidCallback onDelete;

  @override
  State<_EbayListingCard> createState() => _EbayListingCardState();
}

class _EbayListingCardState extends State<_EbayListingCard> {
  late final TextEditingController _titleCtrl;
  late final TextEditingController _priceCtrl;
  late final TextEditingController _descCtrl;
  late final TextEditingController _shippingCtrl;
  late final TextEditingController _notesCtrl;

  int _selectedPhotoIndex = 0;
  bool _showOriginalOnly = false;
  String? _titleError;
  String? _priceError;

  @override
  void initState() {
    super.initState();
    _titleCtrl = TextEditingController(text: widget.listing.title);
    _priceCtrl = TextEditingController(
      text: widget.listing.suggestedPrice.toStringAsFixed(2),
    );
    _descCtrl = TextEditingController(text: widget.listing.description);
    _shippingCtrl = TextEditingController(text: widget.listing.shippingTier);
    _notesCtrl = TextEditingController();
  }

  @override
  void didUpdateWidget(covariant _EbayListingCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.listing.id != widget.listing.id) {
      _titleCtrl.text = widget.listing.title;
      _priceCtrl.text = widget.listing.suggestedPrice.toStringAsFixed(2);
      _descCtrl.text = widget.listing.description;
      _shippingCtrl.text = widget.listing.shippingTier;
      _notesCtrl.clear();
      _selectedPhotoIndex = 0;
    }
  }

  @override
  void dispose() {
    _titleCtrl.dispose();
    _priceCtrl.dispose();
    _descCtrl.dispose();
    _shippingCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  void _submitPublish(String mode) {
    final title = _titleCtrl.text.trim();
    final price = double.tryParse(_priceCtrl.text.trim().replaceAll(',', '.'));

    String? nextTitleErr;
    String? nextPriceErr;
    if (title.isEmpty) {
      nextTitleErr = 'Listing title cannot be empty.';
    } else if (title.length > 80) {
      nextTitleErr = 'Keep title at or under 80 characters.';
    }
    if (price == null || price < 0) {
      nextPriceErr = 'Enter a valid non-negative price.';
    }

    if (nextTitleErr != null || nextPriceErr != null) {
      setState(() {
        _titleError = nextTitleErr;
        _priceError = nextPriceErr;
      });
      return;
    }

    setState(() {
      _titleError = null;
      _priceError = null;
    });

    final edits = ResaleListingUpdateRequest(
      title: title,
      suggestedPrice: price,
      description: _descCtrl.text.trim(),
      shippingTier: _shippingCtrl.text.trim(),
    );
    widget.onApprovePublish(mode, _notesCtrl.text.trim(), edits);
  }

  String _currencySymbol(String currency) {
    switch (currency.toUpperCase()) {
      case 'EUR':
        return '€';
      case 'USD':
        return r'$';
      case 'GBP':
        return '£';
      default:
        return '$currency ';
    }
  }

  @override
  Widget build(BuildContext context) {
    final listing = widget.listing;
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final symbol = _currencySymbol(listing.currency);

    late final String statusLabel;
    late final Color statusSurface;
    late final Color statusColor;
    late final IconData statusIcon;

    switch (listing.status) {
      case 'published':
        statusLabel = 'Published';
        statusSurface = tokens.successSurface;
        statusColor = tokens.successAccent;
        statusIcon = Icons.check_circle_outline_rounded;
      case 'draft_saved':
      case 'approved':
        statusLabel = 'Draft Saved';
        statusSurface = tokens.successSurface;
        statusColor = tokens.successAccent;
        statusIcon = Icons.drafts_outlined;
      case 'rejected':
        statusLabel = 'Rejected';
        statusSurface = tokens.dangerSurface;
        statusColor = tokens.dangerAccent;
        statusIcon = Icons.cancel_outlined;
      case 'publish_failed':
        statusLabel = 'Failed';
        statusSurface = tokens.dangerSurface;
        statusColor = tokens.dangerAccent;
        statusIcon = Icons.error_outline_rounded;
      default:
        statusLabel = 'Pending A4';
        statusSurface = tokens.warningSurface;
        statusColor = tokens.warningAccent;
        statusIcon = Icons.schedule_rounded;
    }

    final photos = listing.photos;
    final activePhoto = photos.isEmpty
        ? null
        : photos[_selectedPhotoIndex.clamp(0, photos.length - 1)];

    return CalmCard(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 5,
                      ),
                      decoration: BoxDecoration(
                        color: statusSurface,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: statusColor),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          ExcludeSemantics(
                            child: Icon(
                              statusIcon,
                              size: 14,
                              color: statusColor,
                            ),
                          ),
                          const SizedBox(width: 5),
                          Text(
                            statusLabel,
                            style: textTheme.labelMedium?.copyWith(
                              color: statusColor,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                    Chip(
                      label: Text(listing.marketplace),
                      visualDensity: VisualDensity.compact,
                    ),
                    if (listing.minCompPrice != null &&
                        listing.maxCompPrice != null)
                      Chip(
                        label: Text(
                          'Comps: $symbol${listing.minCompPrice!.toStringAsFixed(0)}–$symbol${listing.maxCompPrice!.toStringAsFixed(0)}',
                        ),
                        visualDensity: VisualDensity.compact,
                      ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Delete ${listing.title}',
                onPressed: widget.isBusy ? null : widget.onDelete,
                icon: Icon(
                  Icons.delete_outline_rounded,
                  color: tokens.mutedText,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Semantics(
            header: true,
            child: Text(listing.title, style: textTheme.titleLarge),
          ),
          if (listing.publishError.isNotEmpty) ...[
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
                        listing.publishError,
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
          if (activePhoto != null) ...[
            const SizedBox(height: 14),
            _BeforeAfterPreview(
              photo: activePhoto,
              photoCount: photos.length,
              selectedIndex: _selectedPhotoIndex,
              showOriginalOnly: _showOriginalOnly,
              onSelectIndex: (idx) => setState(() => _selectedPhotoIndex = idx),
              onToggleOriginal: (val) =>
                  setState(() => _showOriginalOnly = val),
            ),
          ],
          const SizedBox(height: 16),
          if (listing.isEditable) ...[
            TextField(
              controller: _titleCtrl,
              maxLength: 80,
              onChanged: (_) {
                if (_titleError != null) setState(() => _titleError = null);
              },
              decoration: InputDecoration(
                labelText: 'Listing title (max 80 chars)',
                errorText: _titleError,
              ),
            ),
            const SizedBox(height: 10),
            LayoutBuilder(
              builder: (context, constraints) {
                final priceField = TextField(
                  controller: _priceCtrl,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  onChanged: (_) {
                    if (_priceError != null) setState(() => _priceError = null);
                  },
                  decoration: InputDecoration(
                    labelText: 'Price (${listing.currency})',
                    errorText: _priceError,
                  ),
                );
                final shippingField = TextField(
                  controller: _shippingCtrl,
                  decoration: const InputDecoration(labelText: 'Shipping'),
                );
                final textScale =
                    MediaQuery.textScalerOf(context).scale(14) / 14.0;

                if (constraints.maxWidth >= 520 && textScale <= 1.35) {
                  return Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(flex: 2, child: priceField),
                      const SizedBox(width: 12),
                      Expanded(flex: 3, child: shippingField),
                    ],
                  );
                }

                return Column(
                  children: [
                    priceField,
                    const SizedBox(height: 10),
                    shippingField,
                  ],
                );
              },
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _descCtrl,
              minLines: 2,
              maxLines: 4,
              decoration: const InputDecoration(labelText: 'Description'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _notesCtrl,
              decoration: InputDecoration(
                labelText: 'Decision note for ${listing.title} (optional)',
                hintText: 'Add a note for the A4 audit log…',
              ),
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                FilledButton.icon(
                  onPressed: widget.isBusy
                      ? null
                      : () => _submitPublish('publish'),
                  icon: const Icon(Icons.publish_rounded, size: 18),
                  label: Semantics(
                    label: 'Approve and publish ${listing.title}',
                    excludeSemantics: true,
                    child: const Text('Approve & Publish'),
                  ),
                ),
                OutlinedButton.icon(
                  onPressed: widget.isBusy
                      ? null
                      : () => _submitPublish('draft_only'),
                  icon: const Icon(Icons.save_outlined, size: 18),
                  label: Semantics(
                    label: 'Save ${listing.title} as eBay draft',
                    excludeSemantics: true,
                    child: const Text('Save Draft'),
                  ),
                ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: tokens.dangerAccent,
                    side: BorderSide(color: tokens.dangerAccent),
                  ),
                  onPressed: widget.isBusy
                      ? null
                      : () => widget.onReject(_notesCtrl.text.trim()),
                  icon: const Icon(Icons.close_rounded, size: 18),
                  label: Semantics(
                    label: 'Reject ${listing.title}',
                    excludeSemantics: true,
                    child: const Text('Reject'),
                  ),
                ),
              ],
            ),
          ] else ...[
            MergeSemantics(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '$symbol${listing.suggestedPrice.toStringAsFixed(2)} · ${listing.shippingTier}',
                    style: textTheme.titleMedium,
                  ),
                  if (listing.description.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(listing.description, style: textTheme.bodyMedium),
                  ],
                ],
              ),
            ),
          ],
          if ((listing.ebayListingUrl != null &&
                  listing.ebayListingUrl!.isNotEmpty) ||
              (listing.vaultPath != null &&
                  listing.vaultPath!.isNotEmpty)) ...[
            const SizedBox(height: 14),
            Wrap(
              spacing: 10,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if (listing.ebayListingUrl != null &&
                    listing.ebayListingUrl!.isNotEmpty)
                  OutlinedButton.icon(
                    onPressed: widget.onOpenEbay,
                    icon: const Icon(Icons.open_in_new_rounded, size: 18),
                    label: Semantics(
                      label: 'Open ${listing.title} on eBay',
                      excludeSemantics: true,
                      child: const Text('Open on eBay'),
                    ),
                  ),
                if (listing.vaultPath != null && listing.vaultPath!.isNotEmpty)
                  Chip(
                    avatar: const ExcludeSemantics(
                      child: Icon(Icons.description_outlined, size: 16),
                    ),
                    label: Text(listing.vaultPath!),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _BeforeAfterPreview extends StatelessWidget {
  const _BeforeAfterPreview({
    required this.photo,
    required this.photoCount,
    required this.selectedIndex,
    required this.showOriginalOnly,
    required this.onSelectIndex,
    required this.onToggleOriginal,
  });

  final ResalePhotoPair photo;
  final int photoCount;
  final int selectedIndex;
  final bool showOriginalOnly;
  final ValueChanged<int> onSelectIndex;
  final ValueChanged<bool> onToggleOriginal;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: tokens.elevatedSurface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: tokens.subtleBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text('Before vs. After Polish', style: textTheme.titleSmall),
              if (photoCount > 1)
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (var i = 0; i < photoCount; i++)
                      ChoiceChip(
                        label: Text('Photo ${i + 1}'),
                        selected: selectedIndex == i,
                        onSelected: (_) => onSelectIndex(i),
                      ),
                  ],
                ),
            ],
          ),
          const SizedBox(height: 10),
          LayoutBuilder(
            builder: (context, constraints) {
              final sideBySide = constraints.maxWidth >= 480;
              if (sideBySide) {
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: _PhotoFrame(
                        label: 'Original',
                        url: photo.beforeUrl,
                        width: photo.width,
                        height: photo.height,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _PhotoFrame(
                        label: 'Polished',
                        url: photo.afterUrl,
                        width: photo.width,
                        height: photo.height,
                        highlighted: true,
                      ),
                    ),
                  ],
                );
              }

              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      ChoiceChip(
                        label: const Text('Polished'),
                        selected: !showOriginalOnly,
                        onSelected: (_) => onToggleOriginal(false),
                      ),
                      ChoiceChip(
                        label: const Text('Original'),
                        selected: showOriginalOnly,
                        onSelected: (_) => onToggleOriginal(true),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  _PhotoFrame(
                    label: showOriginalOnly ? 'Original' : 'Polished',
                    url: showOriginalOnly ? photo.beforeUrl : photo.afterUrl,
                    width: photo.width,
                    height: photo.height,
                    highlighted: !showOriginalOnly,
                  ),
                ],
              );
            },
          ),
          if (photo.adjustments.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final adj in photo.adjustments)
                  Chip(
                    label: Text(adj),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _PhotoFrame extends StatelessWidget {
  const _PhotoFrame({
    required this.label,
    required this.url,
    required this.width,
    required this.height,
    this.highlighted = false,
  });

  final String label;
  final String url;
  final int width;
  final int height;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;
    final primary = Theme.of(context).colorScheme.primary;
    final dimText = (width > 0 && height > 0) ? '${width}x$height' : '';

    Widget fallback = Container(
      height: 150,
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      color: tokens.cardSurface,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          ExcludeSemantics(
            child: Icon(
              highlighted
                  ? Icons.auto_fix_high_rounded
                  : Icons.photo_outlined,
              size: 26,
              color: highlighted ? primary : tokens.mutedText,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            '$label preview',
            style: textTheme.bodySmall,
            textAlign: TextAlign.center,
          ),
          if (dimText.isNotEmpty)
            Text(
              dimText,
              style: textTheme.labelSmall?.copyWith(color: tokens.mutedText),
            ),
        ],
      ),
    );

    final imageWidget = url.isEmpty
        ? fallback
        : Image.network(
            url,
            height: 150,
            width: double.infinity,
            fit: BoxFit.cover,
            semanticLabel: '$label item photo',
            loadingBuilder: (context, child, progress) {
              if (progress == null) return child;
              return SizedBox(
                height: 150,
                child: Center(
                  child: CalmLoadingIndicator(
                    label: 'Loading $label photo',
                    compact: true,
                  ),
                ),
              );
            },
            errorBuilder: (_, _, _) => fallback,
          );

    return MergeSemantics(
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: highlighted ? primary : tokens.controlBorder,
            width: highlighted ? 1.5 : 1,
          ),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              color: tokens.cardSurface,
              child: Text(
                label,
                style: textTheme.labelMedium?.copyWith(
                  color: highlighted ? primary : tokens.mutedText,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            imageWidget,
          ],
        ),
      ),
    );
  }
}
