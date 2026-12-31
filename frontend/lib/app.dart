import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'data/repositories/focus_repository.dart';
import 'data/services/api_client.dart';
import 'data/services/photo_picker_service.dart';
import 'data/services/speech_service.dart';
import 'data/services/url_opener_service.dart';
import 'ui/core/app_shell.dart';
import 'ui/core/theme.dart';
import 'ui/features/approvals/view_models/approvals_view_model.dart';
import 'ui/features/approvals/views/approvals_screen.dart';
import 'ui/features/brain_dump/view_models/brain_dump_view_model.dart';
import 'ui/features/brain_dump/views/brain_dump_screen.dart';
import 'ui/features/documents/view_models/documents_view_model.dart';
import 'ui/features/documents/views/documents_screen.dart';
import 'ui/features/ebay/view_models/ebay_view_model.dart';
import 'ui/features/ebay/views/ebay_screen.dart';
import 'ui/features/rituals/view_models/rituals_view_model.dart';
import 'ui/features/rituals/views/rituals_screen.dart';
import 'ui/features/today/view_models/today_view_model.dart';
import 'ui/features/today/views/today_screen.dart';
import 'ui/features/vault/view_models/vault_view_model.dart';
import 'ui/features/vault/views/vault_screen.dart';

class FocusOsApp extends StatefulWidget {
  const FocusOsApp({
    super.key,
    this.repository,
    this.speechService,
    this.photoPickerService,
    this.urlOpenerService,
    this.initialLocation = '/today',
    this.initialThemeMode = ThemeMode.dark,
  });

  final FocusRepository? repository;
  final SpeechService? speechService;
  final PhotoPickerService? photoPickerService;
  final UrlOpenerService? urlOpenerService;
  final String initialLocation;
  final ThemeMode initialThemeMode;

  @override
  State<FocusOsApp> createState() => _FocusOsAppState();
}

class _FocusOsAppState extends State<FocusOsApp> {
  ApiClient? _ownedApiClient;
  late final FocusRepository _repository;
  late final SpeechService _speechService;
  late final PhotoPickerService _photoPickerService;
  late final UrlOpenerService _urlOpenerService;
  late final TodayViewModel _todayViewModel;
  late final BrainDumpViewModel _brainDumpViewModel;
  late final VaultViewModel _vaultViewModel;
  late final DocumentsViewModel _documentsViewModel;
  late final EbayViewModel _ebayViewModel;
  late final RitualsViewModel _ritualsViewModel;
  late final ApprovalsViewModel _approvalsViewModel;
  late final GoRouter _router;

  late ThemeMode _themeMode;
  final ValueNotifier<int> _pendingApprovalsCount = ValueNotifier<int>(0);

  @override
  void initState() {
    super.initState();
    _themeMode = widget.initialThemeMode;

    if (widget.repository != null) {
      _repository = widget.repository!;
    } else {
      _ownedApiClient = ApiClient();
      _repository = HttpFocusRepository(apiClient: _ownedApiClient!);
    }
    _speechService = widget.speechService ?? createSpeechService();
    _photoPickerService =
        widget.photoPickerService ?? createPhotoPickerService();
    _urlOpenerService = widget.urlOpenerService ?? createUrlOpenerService();

    _todayViewModel = TodayViewModel(
      repository: _repository,
      onPendingApprovalsChanged: (count) =>
          _pendingApprovalsCount.value = count,
    );
    _brainDumpViewModel = BrainDumpViewModel(
      repository: _repository,
      speechService: _speechService,
      onDumpTriaged: () {
        _todayViewModel.loadAll();
      },
    );
    _vaultViewModel = VaultViewModel(repository: _repository);
    _documentsViewModel = DocumentsViewModel(
      repository: _repository,
      photoPicker: _photoPickerService,
      urlOpener: _urlOpenerService,
      onDocumentsChanged: () {
        _todayViewModel.loadAll();
        _approvalsViewModel.load();
      },
    );
    _approvalsViewModel = ApprovalsViewModel(
      repository: _repository,
      onPendingCountChanged: (count) => _pendingApprovalsCount.value = count,
    );
    _ebayViewModel = EbayViewModel(
      repository: _repository,
      photoPicker: _photoPickerService,
      urlOpener: _urlOpenerService,
      onApprovalsChanged: () {
        _approvalsViewModel.load();
      },
    );
    _ritualsViewModel = RitualsViewModel(
      repository: _repository,
      onApprovalsChanged: () {
        _approvalsViewModel.load();
      },
      onBriefingUpdated: () {
        _todayViewModel.loadAll();
      },
    );

    _router = GoRouter(
      initialLocation: widget.initialLocation,
      routes: [
        GoRoute(path: '/', redirect: (_, _) => '/today'),
        StatefulShellRoute.indexedStack(
          builder: (context, state, navigationShell) {
            return ValueListenableBuilder<int>(
              valueListenable: _pendingApprovalsCount,
              builder: (context, pendingCount, _) {
                return AppShell(
                  navigationShell: navigationShell,
                  themeMode: _themeMode,
                  onToggleTheme: _toggleThemeMode,
                  pendingApprovalsCount: pendingCount,
                );
              },
            );
          },
          branches: [
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: '/today',
                  builder: (context, state) =>
                      TodayScreen(viewModel: _todayViewModel),
                ),
              ],
            ),
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: '/dump',
                  builder: (context, state) =>
                      BrainDumpScreen(viewModel: _brainDumpViewModel),
                ),
              ],
            ),
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: '/vault',
                  builder: (context, state) =>
                      VaultScreen(viewModel: _vaultViewModel),
                ),
                GoRoute(
                  path: '/documents',
                  builder: (context, state) => DocumentsScreen(
                    viewModel: _documentsViewModel,
                    onStartTwoMinFocus: (doc) async {
                      await _todayViewModel.startFocus(
                        customTitle: doc.title,
                        mode: 'body_double',
                        durationMinutes: 2,
                        currentStep: doc.firstStep.isNotEmpty
                            ? doc.firstStep
                            : 'Open the filed PDF and read the top paragraph.',
                      );
                      if (context.mounted) {
                        context.go('/today');
                      }
                    },
                  ),
                ),
              ],
            ),
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: '/rituals',
                  builder: (context, state) =>
                      RitualsScreen(viewModel: _ritualsViewModel),
                ),
              ],
            ),
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: '/approvals',
                  builder: (context, state) =>
                      ApprovalsScreen(viewModel: _approvalsViewModel),
                ),
                GoRoute(
                  path: '/ebay',
                  builder: (context, state) =>
                      EbayScreen(viewModel: _ebayViewModel),
                ),
              ],
            ),
          ],
        ),
      ],
    );

    // Kick off initial data fetches cleanly on startup.
    _todayViewModel.loadAll();
    _brainDumpViewModel.loadRecent();
    _vaultViewModel.initialize();
    _documentsViewModel.load();
    _ebayViewModel.load();
    _ritualsViewModel.loadAll();
    _approvalsViewModel.load();
  }

  void _toggleThemeMode() {
    setState(() {
      _themeMode = _themeMode == ThemeMode.dark
          ? ThemeMode.light
          : ThemeMode.dark;
    });
  }

  @override
  void dispose() {
    _router.dispose();
    _todayViewModel.dispose();
    _brainDumpViewModel.dispose();
    _vaultViewModel.dispose();
    _documentsViewModel.dispose();
    _ebayViewModel.dispose();
    _ritualsViewModel.dispose();
    _approvalsViewModel.dispose();
    _pendingApprovalsCount.dispose();
    _ownedApiClient?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'Focus OS',
      debugShowCheckedModeBanner: false,
      themeMode: _themeMode,
      theme: FocusTheme.light(),
      darkTheme: FocusTheme.dark(),
      routerConfig: _router,
    );
  }
}
