import 'package:material_ui/material_ui.dart';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/ui/core/theme.dart';
import 'package:focus_os_app/ui/core/widgets/calm_card.dart';
import 'package:focus_os_app/ui/core/widgets/calm_loading.dart';
import 'package:focus_os_app/ui/core/widgets/time_chip.dart';
import '../view_models/brain_dump_view_model.dart';

class BrainDumpScreen extends StatefulWidget {
  const BrainDumpScreen({super.key, required this.viewModel});

  final BrainDumpViewModel viewModel;

  @override
  State<BrainDumpScreen> createState() => _BrainDumpScreenState();
}

class _BrainDumpScreenState extends State<BrainDumpScreen> {
  final TextEditingController _dumpController = TextEditingController();
  String _textBeforeVoice = '';

  @override
  void dispose() {
    _dumpController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final res = await widget.viewModel.submitDump(_dumpController.text);
    if (res != null && mounted) {
      _dumpController.clear();
    }
  }

  void _toggleVoice() {
    if (!widget.viewModel.isListening) {
      _textBeforeVoice = _dumpController.text.trim();
    }
    widget.viewModel.toggleDictation(
      onTranscript: (transcript) {
        final combined = _textBeforeVoice.isEmpty
            ? transcript
            : '$_textBeforeVoice $transcript';
        _dumpController.value = TextEditingValue(
          text: combined,
          selection: TextSelection.collapsed(offset: combined.length),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final vm = widget.viewModel;
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return ListenableBuilder(
      listenable: vm,
      builder: (context, _) {
        final latest = vm.latestDump;

        return RefreshIndicator(
          onRefresh: vm.loadRecent,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Semantics(
                  header: true,
                  child: Text(
                    'Brain Dump → Plan',
                    semanticsLabel: 'Brain Dump to Plan',
                    style: textTheme.headlineMedium,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  'Unload working memory first. Focus OS extracts Top 3, a 2-min Quick Win, and archives to ~/Vault/Inbox/.',
                  style: textTheme.bodySmall?.copyWith(color: tokens.mutedText),
                ),
                const SizedBox(height: 20),
                CalmCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      TextField(
                        controller: _dumpController,
                        minLines: 4,
                        maxLines: 8,
                        textInputAction: TextInputAction.newline,
                        decoration: const InputDecoration(
                          labelText: 'Brain dump thoughts',
                          hintText:
                              'Speak or type everything swirling in your head…\n'
                              'e.g., Need to reply to dentist, pay tax letter before Friday, list old keyboard on eBay',
                          alignLabelWithHint: true,
                        ),
                      ),
                      if (vm.voiceMessage != null) ...[
                        const SizedBox(height: 10),
                        Semantics(
                          container: true,
                          liveRegion: true,
                          child: Row(
                            children: [
                              ExcludeSemantics(
                                child: Icon(
                                  vm.isListening
                                      ? Icons.graphic_eq_rounded
                                      : Icons.info_outline_rounded,
                                  size: 16,
                                  color: vm.isListening
                                      ? tokens.quickWinAccent
                                      : tokens.mutedText,
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  vm.voiceMessage!,
                                  style: textTheme.bodySmall,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                      if (vm.errorMessage != null) ...[
                        const SizedBox(height: 10),
                        Semantics(
                          container: true,
                          liveRegion: true,
                          child: Row(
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
                                  vm.errorMessage!,
                                  style: textTheme.bodySmall?.copyWith(
                                    color: tokens.dangerAccent,
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                      const SizedBox(height: 16),
                      Wrap(
                        spacing: 10,
                        runSpacing: 10,
                        alignment: WrapAlignment.spaceBetween,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: [
                              FilterChip(
                                label: const Text('Auto-create tasks'),
                                selected: vm.autoCreateTasks,
                                onSelected: vm.setAutoCreateTasks,
                              ),
                              FilterChip(
                                label: const Text('Save to ~/Vault/Inbox/'),
                                selected: vm.saveToVault,
                                onSelected: vm.setSaveToVault,
                              ),
                            ],
                          ),
                          Wrap(
                            spacing: 10,
                            runSpacing: 10,
                            children: [
                              OutlinedButton.icon(
                                onPressed: vm.isSubmitting
                                    ? null
                                    : _toggleVoice,
                                icon: Icon(
                                  vm.isListening
                                      ? Icons.stop_circle_outlined
                                      : Icons.mic_none_rounded,
                                  size: 20,
                                ),
                                label: Text(
                                  vm.isListening ? 'Stop Voice' : 'Dictate',
                                ),
                              ),
                              FilledButton.icon(
                                onPressed: vm.isSubmitting ? null : _submit,
                                icon: vm.isSubmitting
                                    ? const CalmLoadingIndicator(
                                        label: 'Triaging brain dump',
                                        compact: true,
                                      )
                                    : const Icon(
                                        Icons.auto_awesome_rounded,
                                        size: 18,
                                      ),
                                label: Text(
                                  vm.isSubmitting
                                      ? 'Triaging…'
                                      : 'Triage & Plan',
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                if (latest != null) ...[
                  const SizedBox(height: 24),
                  _TriageResultCard(dump: latest),
                ],
                const SizedBox(height: 24),
                Semantics(
                  header: true,
                  child: Text('Recent Dumps', style: textTheme.titleLarge),
                ),
                const SizedBox(height: 12),
                if (vm.isLoading && vm.recentDumps.isEmpty)
                  const Center(
                    child: CalmLoadingIndicator(label: 'Loading recent dumps'),
                  )
                else if (vm.recentDumps.isEmpty)
                  CalmCard(
                    child: Text(
                      'No brain dumps yet. Toss in a messy thought above and Focus OS will turn it into a calm plan.',
                      style: textTheme.bodySmall,
                    ),
                  )
                else
                  Column(
                    children: [
                      for (var i = 0; i < vm.recentDumps.length; i++) ...[
                        _RecentDumpTile(dump: vm.recentDumps[i]),
                        if (i < vm.recentDumps.length - 1)
                          const SizedBox(height: 10),
                      ],
                    ],
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _TriageResultCard extends StatelessWidget {
  const _TriageResultCard({required this.dump});

  final BrainDump dump;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return CalmCard(
      borderColor: Theme.of(context).colorScheme.primary,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Semantics(
                header: true,
                child: Text('Triage Plan', style: textTheme.titleLarge),
              ),
              Chip(
                label: Text(dump.providerUsed),
                visualDensity: VisualDensity.compact,
              ),
              if (dump.vaultPath != null && dump.vaultPath!.isNotEmpty)
                Chip(
                  avatar: const ExcludeSemantics(
                    child: Icon(Icons.description_outlined, size: 16),
                  ),
                  label: Text(dump.vaultPath!),
                  visualDensity: VisualDensity.compact,
                ),
            ],
          ),
          if (dump.summary.isNotEmpty) ...[
            const SizedBox(height: 10),
            Semantics(
              container: true,
              liveRegion: true,
              child: Text(dump.summary, style: textTheme.bodyLarge),
            ),
          ],
          if (dump.quickWinStep.isNotEmpty) ...[
            const SizedBox(height: 14),
            MergeSemantics(
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: tokens.quickWinSurface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: tokens.quickWinBorder),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    ExcludeSemantics(
                      child: Icon(
                        Icons.bolt_rounded,
                        color: tokens.quickWinAccent,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '2-Minute Quick Win',
                            style: textTheme.labelLarge?.copyWith(
                              color: tokens.quickWinAccent,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(dump.quickWinStep, style: textTheme.bodyMedium),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
          if (dump.suggestions.isNotEmpty) ...[
            const SizedBox(height: 16),
            Semantics(
              header: true,
              child: Text('Extracted Actions', style: textTheme.titleMedium),
            ),
            const SizedBox(height: 10),
            for (var i = 0; i < dump.suggestions.length; i++) ...[
              _SuggestionRow(suggestion: dump.suggestions[i]),
              if (i < dump.suggestions.length - 1) const SizedBox(height: 10),
            ],
          ],
        ],
      ),
    );
  }
}

class _SuggestionRow extends StatelessWidget {
  const _SuggestionRow({required this.suggestion});

  final TriagedTaskSuggestion suggestion;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final textTheme = Theme.of(context).textTheme;

    return MergeSemantics(
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: tokens.elevatedSurface,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: tokens.subtleBorder),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(suggestion.title, style: textTheme.titleSmall),
                if (suggestion.isTop3)
                  const Chip(
                    label: Text('Top 3'),
                    visualDensity: VisualDensity.compact,
                  ),
                if (suggestion.isQuickWin)
                  const Chip(
                    label: Text('Quick Win'),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
            if (suggestion.firstStep.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(
                'Step 1: ${suggestion.firstStep}',
                style: textTheme.bodySmall,
              ),
            ],
            const SizedBox(height: 8),
            TimeChip(
              estMinutes: suggestion.estMinutes,
              bufferMinutes: suggestion.bufferMinutes,
              highlight: suggestion.isQuickWin,
            ),
          ],
        ),
      ),
    );
  }
}

class _RecentDumpTile extends StatelessWidget {
  const _RecentDumpTile({required this.dump});

  final BrainDump dump;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return MergeSemantics(
      child: CalmCard(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              dump.summary.isNotEmpty ? dump.summary : dump.rawText,
              style: textTheme.titleSmall,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                Text(
                  '${dump.suggestions.length} task${dump.suggestions.length == 1 ? '' : 's'}',
                  style: textTheme.bodySmall,
                ),
                if (dump.vaultPath != null)
                  Text('· ${dump.vaultPath}', style: textTheme.bodySmall),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
