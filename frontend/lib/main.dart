import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'core/token_storage.dart';
import 'providers/auth_provider.dart';
import 'providers/chat_provider.dart';
import 'screens/bot_screen.dart';
import 'screens/login_screen.dart';
import 'services/api_client.dart';
import 'services/auth_service.dart';
import 'services/chat_service.dart';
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

    return MultiProvider(
      providers: [
        ChangeNotifierProvider(
          create: (_) => AuthProvider(
            authService: authService,
            tokenStorage: tokenStorage,
          )..checkStoredSession(),
        ),
        ChangeNotifierProvider(
          create: (_) => ChatProvider(
            chatService: chatService,
            jobService: jobService,
            tokenStorage: tokenStorage,
          ),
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
                ? const BotScreen()
                : const LoginScreen();
          },
        ),
      ),
    );
  }
}
