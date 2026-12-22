import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/chat_models.dart';
import '../models/job_models.dart';
import '../providers/auth_provider.dart';
import '../providers/chat_provider.dart';
import '../services/voice_service.dart';

class BotScreen extends StatefulWidget {
  const BotScreen({super.key});

  @override
  State<BotScreen> createState() => _BotScreenState();
}

class _BotScreenState extends State<BotScreen> {
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  final VoiceService _voiceService = VoiceService();

  bool _isListening = false;
  bool _ttsOn = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final auth = context.read<AuthProvider>();
      final chat = context.read<ChatProvider>();
      final botReply = await chat.initChat(
        preferredLanguage: auth.preferredLanguage,
      );
      _scrollToBottom();
      if (botReply != null && mounted) {
        await _voiceService.speak(botReply, chat.language);
      }
    });
  }

  @override
  void dispose() {
    _textController.dispose();
    _scrollController.dispose();
    _voiceService.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _sendTypedOrSpoken(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    _textController.clear();
    if (_isListening) {
      await _voiceService.stopListening();
      if (!mounted) return;
      setState(() => _isListening = false);
    }

    final chat = context.read<ChatProvider>();
    _scrollToBottom();
    final botReply = await chat.sendMessage(trimmed);
    _scrollToBottom();
    if (botReply != null && mounted) {
      await _voiceService.speak(botReply, chat.language);
    }
  }

  Future<void> _toggleMic() async {
    final chat = context.read<ChatProvider>();
    if (_isListening) {
      await _voiceService.stopListening();
      setState(() => _isListening = false);
      return;
    }

    final started = await _voiceService.startListening(
      language: chat.language,
      onResult: (words) {
        if (!mounted) return;
        setState(() {
          _textController.text = words;
          _textController.selection = TextSelection.fromPosition(
            TextPosition(offset: _textController.text.length),
          );
        });
      },
      onStatus: (status) {
        if (!mounted) return;
        if (status == 'notListening' || status == 'done' || status == 'error') {
          setState(() => _isListening = false);
        }
      },
    );

    if (!started && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content:
              Text('Microphone permission or speech recognition unavailable'),
        ),
      );
      return;
    }
    setState(() => _isListening = true);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final chat = context.watch<ChatProvider>();

    final showJobCards = chat.profileComplete && chat.suggestedJobs.isNotEmpty;
    final totalItems = chat.messages.length + (showJobCards ? 1 : 0);

    return Scaffold(
      appBar: AppBar(
        title: const Text('JobSanthai Bot'),
        actions: [
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: OutlinedButton(
              onPressed: () async {
                await chat.toggleLanguage();
              },
              child: Text(
                chat.language == 'ta' ? 'தமிழ் (ta-IN)' : 'EN (en-IN)',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ),
          IconButton(
            tooltip: _ttsOn ? 'Mute voice' : 'Unmute voice',
            icon: Icon(_ttsOn ? Icons.volume_up : Icons.volume_off),
            onPressed: () {
              setState(() => _ttsOn = !_ttsOn);
              _voiceService.setTtsEnabled(_ttsOn);
            },
          ),
          IconButton(
            tooltip: 'Logout',
            icon: const Icon(Icons.logout),
            onPressed: () async {
              await _voiceService.stopSpeaking();
              chat.reset();
              await auth.logout();
            },
          ),
        ],
      ),
      body: Column(
        children: [
          if (chat.profile != null) _ProfileSummaryBar(profile: chat.profile!),
          if (chat.error != null)
            MaterialBanner(
              content: Text(chat.error!),
              actions: [
                TextButton(
                  onPressed: () => chat.initChat(),
                  child: const Text('Retry'),
                ),
              ],
            ),
          Expanded(
            child: ListView.builder(
              controller: _scrollController,
              padding: const EdgeInsets.all(12),
              itemCount: totalItems,
              itemBuilder: (context, index) {
                if (showJobCards && index == chat.messages.length) {
                  return _SuggestedJobsInChat(
                    jobs: chat.suggestedJobs,
                    language: chat.language,
                    awaitingConfirmation: chat.awaitingApplyConfirmation,
                    onApplyAllTap: () => _sendTypedOrSpoken(
                      chat.language == 'ta' ? 'apply pannunga' : 'apply',
                    ),
                    onConfirmYes: () => _sendTypedOrSpoken('yes'),
                    onConfirmNo: () => _sendTypedOrSpoken('no'),
                  );
                }
                final msg = chat.messages[index];
                return _ChatBubble(
                  message: msg,
                  onSpeak: () =>
                      _voiceService.speak(msg.messageText, msg.language),
                );
              },
            ),
          ),
          if (chat.isLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 6),
              child: LinearProgressIndicator(minHeight: 2),
            ),
          _InputBar(
            controller: _textController,
            isListening: _isListening,
            isLoading: chat.isLoading,
            language: chat.language,
            onToggleMic: _toggleMic,
            onSend: () => _sendTypedOrSpoken(_textController.text),
          ),
        ],
      ),
    );
  }
}

class _SuggestedJobsInChat extends StatelessWidget {
  final List<SuggestedJobModel> jobs;
  final String language;
  final bool awaitingConfirmation;
  final VoidCallback onApplyAllTap;
  final VoidCallback onConfirmYes;
  final VoidCallback onConfirmNo;

  const _SuggestedJobsInChat({
    required this.jobs,
    required this.language,
    required this.awaitingConfirmation,
    required this.onApplyAllTap,
    required this.onConfirmYes,
    required this.onConfirmNo,
  });

  @override
  Widget build(BuildContext context) {
    final ta = language == 'ta';
    return Container(
      margin: const EdgeInsets.only(top: 8, bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.teal.shade50,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.teal.shade200),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            ta
                ? 'உங்களுக்கான சிறந்த 5 வேலைகள்'
                : 'Top 5 Suggested Jobs For You',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: Colors.teal.shade900,
                ),
          ),
          const SizedBox(height: 8),
          ...jobs.map((job) => Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              job.title,
                              style: const TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: 15,
                              ),
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 3,
                            ),
                            decoration: BoxDecoration(
                              color: job.alreadyApplied
                                  ? Colors.green.shade100
                                  : Colors.teal.shade100,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: Text(
                              job.alreadyApplied
                                  ? (ta ? 'விண்ணப்பிக்கப்பட்டது' : 'Applied')
                                  : '${job.matchScore}% match',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                                color: job.alreadyApplied
                                    ? Colors.green.shade900
                                    : Colors.teal.shade900,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${job.company} • ${job.city} • ${job.shift}',
                        style: TextStyle(
                          color: Colors.grey.shade700,
                          fontSize: 13,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '₹${job.salaryMin} - ₹${job.salaryMax}/mo • ${job.minExperience}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w500,
                          fontSize: 13,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Skills: ${job.requiredSkills}',
                        style: TextStyle(
                          color: Colors.grey.shade600,
                          fontSize: 12,
                        ),
                      ),
                    ],
                  ),
                ),
              )),
          const SizedBox(height: 4),
          if (awaitingConfirmation)
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: onConfirmYes,
                    icon: const Icon(Icons.check),
                    label: Text(ta ? 'ஆம், விண்ணப்பிக்கவும்' : 'Yes, Apply All'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    onPressed: onConfirmNo,
                    child: Text(ta ? 'இல்லை' : 'No'),
                  ),
                ),
              ],
            )
          else
            FilledButton.icon(
              onPressed: onApplyAllTap,
              icon: const Icon(Icons.send_rounded),
              label: Text(
                ta
                    ? 'அனைத்து 5 வேலைகளுக்கும் விண்ணப்பிக்கவும்'
                    : 'Apply to All 5 Jobs',
              ),
            ),
        ],
      ),
    );
  }
}

class _ProfileSummaryBar extends StatelessWidget {
  final CandidateProfileModel profile;

  const _ProfileSummaryBar({required this.profile});

  @override
  Widget build(BuildContext context) {
    final chips = <String>[
      if (profile.role != null) 'Role: ${profile.role}',
      if (profile.city != null) 'City: ${profile.city}',
      if (profile.skills != null) 'Skills: ${profile.skills}',
      if (profile.experience != null) 'Exp: ${profile.experience}',
      if (profile.shift != null) 'Shift: ${profile.shift}',
      if (profile.expectedSalary != null) 'Salary: ₹${profile.expectedSalary}',
    ];
    if (chips.isEmpty) return const SizedBox.shrink();

    return Container(
      width: double.infinity,
      color: Colors.teal.shade50,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: Row(
          children: chips
              .map((c) => Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: Chip(
                      label: Text(c, style: const TextStyle(fontSize: 12)),
                      visualDensity: VisualDensity.compact,
                    ),
                  ))
              .toList(),
        ),
      ),
    );
  }
}

class _ChatBubble extends StatelessWidget {
  final ChatMessageModel message;
  final VoidCallback onSpeak;

  const _ChatBubble({required this.message, required this.onSpeak});

  @override
  Widget build(BuildContext context) {
    final isBot = message.isBot;
    return Align(
      alignment: isBot ? Alignment.centerLeft : Alignment.centerRight,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.78,
        ),
        decoration: BoxDecoration(
          color: isBot ? Colors.grey.shade200 : Colors.teal.shade600,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Flexible(
              child: Text(
                message.messageText,
                style: TextStyle(
                  color: isBot ? Colors.black87 : Colors.white,
                  fontSize: 15,
                ),
              ),
            ),
            if (isBot) ...[
              const SizedBox(width: 6),
              InkWell(
                onTap: onSpeak,
                child: Icon(
                  Icons.volume_up_outlined,
                  size: 18,
                  color: Colors.teal.shade700,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _InputBar extends StatelessWidget {
  final TextEditingController controller;
  final bool isListening;
  final bool isLoading;
  final String language;
  final VoidCallback onToggleMic;
  final VoidCallback onSend;

  const _InputBar({
    required this.controller,
    required this.isListening,
    required this.isLoading,
    required this.language,
    required this.onToggleMic,
    required this.onSend,
  });

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        decoration: BoxDecoration(
          color: Theme.of(context).scaffoldBackgroundColor,
          border: Border(top: BorderSide(color: Colors.grey.shade300)),
        ),
        child: Row(
          children: [
            CircleAvatar(
              backgroundColor: isListening ? Colors.red : Colors.teal,
              child: IconButton(
                icon: Icon(
                  isListening ? Icons.mic : Icons.mic_none,
                  color: Colors.white,
                ),
                onPressed: isLoading ? null : onToggleMic,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextField(
                controller: controller,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => onSend(),
                decoration: InputDecoration(
                  hintText: isListening
                      ? (language == 'ta' ? 'கேட்கிறேன்...' : 'Listening...')
                      : (language == 'ta'
                          ? 'பதில் தட்டச்சு செய்யவும் அல்லது பேசவும்...'
                          : 'Type or speak your answer...'),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(24),
                  ),
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 10,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              icon: const Icon(Icons.send),
              onPressed: isLoading ? null : onSend,
            ),
          ],
        ),
      ),
    );
  }
}
