import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'core/token_storage.dart';
import 'providers/auth_provider.dart';
import 'providers/chat_provider.dart';
import 'providers/dashboard_provider.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'services/ai_search_service.dart';
import 'services/api_client.dart';
import 'services/auth_service.dart';
import 'services/chat_service.dart';
import 'services/dashboard_service.dart';
import 'services/job_service.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const JobSanthaiApp());
}

class JobSanthaiApp extends StatelessWidget {
  const JobSanthaiApp({super.key});

  @override
  Widget build(BuildContext context) {
    final tokenStorage = TokenStorage();
    final apiClient = ApiClient(tokenStorage: tokenStorage);
    final authService = AuthService(apiClient);
    final chatService = ChatService(apiClient);
    final jobService = JobService(apiClient);
    final aiSearchService = AiSearchService(tokenStorage: tokenStorage);
    final dashboardService = DashboardService(tokenStorage: tokenStorage);
    final authProvider = AuthProvider(
      authService: authService,
      tokenStorage: tokenStorage,
    )..checkStoredSession();

    apiClient.onUnauthorized = () => authProvider.logout();
    aiSearchService.onUnauthorized = () => authProvider.logout();
    dashboardService.onUnauthorized = () => authProvider.logout();

    return MultiProvider(
      providers: [
        ChangeNotifierProvider.value(value: authProvider),
        ChangeNotifierProvider(
          create: (_) => ChatProvider(
            chatService: chatService,
            jobService: jobService,
            aiSearchService: aiSearchService,
            tokenStorage: tokenStorage,
          ),
        ),
        ChangeNotifierProvider(
          create: (_) => DashboardProvider(service: dashboardService),
        ),
      ],
      child: MaterialApp(
        title: 'JobSanthai',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
          useMaterial3: true,
        ),
        home: Consumer<AuthProvider>(
          builder: (context, auth, _) {
            return auth.isAuthenticated
                ? const HomeShell()
                : const LoginScreen();
          },
        ),
      ),
    );
  }
}
