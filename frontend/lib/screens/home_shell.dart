import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/chat_provider.dart';
import '../providers/dashboard_provider.dart';
import '../services/voice_service.dart';
import 'bot_screen.dart';
import 'dashboard_screen.dart';
import 'settings_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _currentIndex = 0;
  final VoiceService _sharedVoiceService = VoiceService();

  @override
  void dispose() {
    _sharedVoiceService.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ta = context.watch<ChatProvider>().language == 'ta';

    return Scaffold(
      body: IndexedStack(
        index: _currentIndex,
        children: [
          BotScreen(voiceService: _sharedVoiceService),
          DashboardScreen(
            onExploreBot: () => setState(() => _currentIndex = 0),
          ),
          SettingsScreen(voiceService: _sharedVoiceService),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _currentIndex,
        onDestinationSelected: (idx) {
          setState(() => _currentIndex = idx);
          if (idx == 1) {
            context.read<DashboardProvider>().loadDashboard();
          }
        },
        destinations: [
          NavigationDestination(
            icon: const Icon(Icons.smart_toy_outlined),
            selectedIcon: const Icon(Icons.smart_toy),
            label: ta ? 'AI உதவியாளர்' : 'AI Bot',
          ),
          NavigationDestination(
            icon: const Icon(Icons.dashboard_outlined),
            selectedIcon: const Icon(Icons.dashboard),
            label: ta ? 'டாஷ்போர்டு' : 'Dashboard',
          ),
          NavigationDestination(
            icon: const Icon(Icons.settings_outlined),
            selectedIcon: const Icon(Icons.settings),
            label: ta ? 'அமைப்புகள்' : 'Settings',
          ),
        ],
      ),
    );
  }
}
