import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/chat_models.dart';
import '../models/job_models.dart';
import '../providers/auth_provider.dart';
import '../providers/chat_provider.dart';
import '../providers/dashboard_provider.dart';
import '../services/voice_service.dart';

class BotScreen extends StatefulWidget {
  final VoiceService? voiceService;

  const BotScreen({super.key, this.voiceService});

  @override
  State<BotScreen> createState() => _BotScreenState();
}

class _BotScreenState extends State<BotScreen> {
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  late final VoiceService _voiceService;
  late final bool _ownsVoiceService;

  bool _isRecording = false;
  bool _ttsOn = true;
  String _preSpeechText = '';
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _ownsVoiceService = widget.voiceService == null;
    _voiceService = widget.voiceService ?? VoiceService();
    _ttsOn = _voiceService.ttsEnabled;
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final auth = context.read<AuthProvider>();
      final chat = context.read<ChatProvider>();
      await _voiceService.refreshInputDevices();
      if (mounted) setState(() {});

      final botReply = await chat.initChat(
        preferredLanguage: auth.preferredLanguage,
        userEmail: auth.userEmail,
        userName: auth.userName,
      );
      _scrollToBottom();
      if (botReply != null && mounted) {
        await _speakWithStatus(chat, botReply, chat.language);
      }
    });
  }

  @override
  void dispose() {
    _textController.dispose();
    _scrollController.dispose();
    if (_ownsVoiceService) {
      _voiceService.dispose();
    }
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

  Future<void> _speakWithStatus(
    ChatProvider chat,
    String text,
    String language,
  ) async {
    if (!_ttsOn || text.trim().isEmpty) return;
    chat.setVoiceStage(VoiceInteractionStage.speaking);
    await _voiceService.speak(text, language);
    if (mounted &&
        !_isRecording &&
        chat.voiceStage == VoiceInteractionStage.speaking) {
      chat.setVoiceStage(VoiceInteractionStage.idle);
    }
  }

  Future<void> _sendTypedMessage(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    final chat = context.read<ChatProvider>();
    if (_isSubmitting || chat.isLoading || _isRecording) return;

    _isSubmitting = true;
    _preSpeechText = '';
    _textController.clear();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && _isSubmitting) {
        _textController.clear();
      }
    });
    _scrollToBottom();
    try {
      final botReply = await chat.sendMessage(trimmed);
      if (mounted) {
        _textController.clear();
      }
      _scrollToBottom();
      if (mounted &&
          chat.suggestedJobs.any((j) => j.alreadyApplied)) {
        context.read<DashboardProvider>().loadDashboard();
      }
      if (botReply != null && mounted) {
        final lastMsgLang = chat.messages.isNotEmpty
            ? chat.messages.last.language
            : chat.language;
        await _speakWithStatus(chat, botReply, lastMsgLang);
      }
    } finally {
      _isSubmitting = false;
    }
  }

  /// Google-Search-style live voice typing:
  /// Tap 1 -> start live speech recognition -> words stream into _textController
  /// Tap 2 -> stop listening -> user reviews/edits text and clicks Send.
  /// Automatically falls back to Whisper upload if browser STT is unavailable.
  Future<void> _toggleMic() async {
    final chat = context.read<ChatProvider>();
    final ta = chat.language == 'ta';
    if (chat.isLoading || _isSubmitting) return;

    if (!_isRecording) {
      await _voiceService.stopSpeaking();
      if (chat.voiceStage == VoiceInteractionStage.speaking) {
        chat.setVoiceStage(VoiceInteractionStage.idle);
      }
      _preSpeechText = _textController.text.trim();
      final err = await _voiceService.startLiveListening(
        language: chat.language,
        onLiveText: (recognized, _isFinal) {
          if (!mounted || _isSubmitting || !_isRecording) return;
          final combined = _preSpeechText.isEmpty
              ? recognized
              : '$_preSpeechText $recognized'.trim();
          _textController.value = TextEditingValue(
            text: combined,
            selection: TextSelection.collapsed(offset: combined.length),
          );
        },
        onListeningStopped: () {
          if (!mounted) return;
          setState(() => _isRecording = false);
          chat.setVoiceStage(VoiceInteractionStage.idle);
        },
      );
      if (err != null) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(err)),
          );
        }
        return;
      }
      if (!mounted) return;
      setState(() => _isRecording = true);
      chat.setVoiceStage(VoiceInteractionStage.listening);
      return;
    }

    // Second tap: stop listening
    final wasLiveStt = _voiceService.usingLiveStt;
    setState(() => _isRecording = false);
    if (wasLiveStt) {
      await _voiceService.stopRecording();
      chat.setVoiceStage(VoiceInteractionStage.idle);
      return;
    }

    // Whisper fallback path when live browser STT was not available
    chat.setVoiceStage(VoiceInteractionStage.analysing);
    final audio = await _voiceService.stopRecording();
    if (audio == null) {
      chat.setVoiceStage(VoiceInteractionStage.idle);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              ta
                  ? 'ஒலி பதிவு செய்யப்படவில்லை. மீண்டும் பேசவும்.'
                  : 'No audio captured. Please try speaking again.',
            ),
          ),
        );
      }
      return;
    }

    final transcript = await chat.transcribeVoiceAudio(
      audioBytes: audio.bytes,
      filename: audio.filename,
    );
    if (!mounted) return;

    if (transcript == null || transcript.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            ta
                ? 'பேச்சு அடையாளம் காணப்படவில்லை. மீண்டும் முயற்சிக்கவும்.'
                : 'Could not recognize speech. Please try again.',
          ),
        ),
      );
      return;
    }

    final existing = _textController.text.trim();
    final combined = existing.isEmpty ? transcript : '$existing $transcript';
    _textController.value = TextEditingValue(
      text: combined,
      selection: TextSelection.collapsed(offset: combined.length),
    );
  }

  Future<void> _showMicPicker() async {
    final ta = context.read<ChatProvider>().language == 'ta';
    final devices = await _voiceService.refreshInputDevices();
    if (!mounted) return;

    await showModalBottomSheet<void>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.headset_mic, color: Colors.teal),
              title: Text(
                ta ? 'மைக்ரோஃபோன் தேர்வு' : 'Select Microphone Device',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
              subtitle: Text(
                ta
                    ? 'ஹெட்செட் அல்லது கணினி மைக்கைத் தேர்ந்தெடுக்கவும்'
                    : 'Choose headset or laptop microphone',
              ),
            ),
            if (devices.isEmpty)
              Padding(
                padding: const EdgeInsets.all(16),
                child: Text(
                  ta
                      ? 'மைக்ரோஃபோன் அனுமதி வழங்கிய பிறகு சாதனங்கள் தோன்றும்.'
                      : 'Allow microphone permission in browser to list devices.',
                ),
              )
            else
              ...devices.map((d) {
                final selected = _voiceService.selectedDevice?.id == d.id;
                return ListTile(
                  leading: Icon(
                    d.label.toLowerCase().contains('head') ||
                            d.label.toLowerCase().contains('bluetooth')
                        ? Icons.headset_mic
                        : Icons.mic,
                    color: selected ? Colors.teal : Colors.grey,
                  ),
                  title: Text(d.label.isNotEmpty ? d.label : 'Default Microphone'),
                  trailing: selected
                      ? const Icon(Icons.check_circle, color: Colors.teal)
                      : null,
                  onTap: () {
                    setState(() => _voiceService.selectInputDevice(d));
                    Navigator.pop(ctx);
                  },
                );
              }),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final chat = context.watch<ChatProvider>();
    final ta = chat.language == 'ta';

    final showJobCards = chat.profileComplete && chat.suggestedJobs.isNotEmpty;
    final totalItems = chat.messages.length + (showJobCards ? 1 : 0);

    return Scaffold(
      appBar: AppBar(
        title: Text(ta ? 'JobSanthai உதவியாளர்' : 'JobSanthai Bot'),
        actions: [
          IconButton(
            tooltip: ta ? 'புதிய உரையாடல்' : 'New Chat',
            icon: const Icon(Icons.add_comment_outlined),
            onPressed: (chat.isLoading || _isRecording)
                ? null
                : () async {
                    await _voiceService.stopSpeaking();
                    final welcome = chat.startFreshChat(userName: auth.userName);
                    _scrollToBottom();
                    if (mounted) {
                      await _speakWithStatus(chat, welcome, chat.language);
                    }
                  },
          ),
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
            child: FilterChip(
              label: Text(ta ? 'AI தேடல்' : 'AI Search'),
              selected: chat.aiSearchMode,
              onSelected: (_) => chat.toggleAiSearchMode(),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: OutlinedButton(
              onPressed: (chat.isLoading || _isRecording)
                  ? null
                  : () async {
                      await _voiceService.stopSpeaking();
                      await chat.toggleLanguage();
                      _scrollToBottom();
                      if (mounted && chat.messages.length == 1) {
                        await _speakWithStatus(
                          chat,
                          chat.messages.first.messageText,
                          chat.language,
                        );
                      }
                    },
              child: Text(
                ta ? 'தமிழ்' : 'English',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ),
          IconButton(
            tooltip: ta
                ? (_ttsOn ? 'குரல் நிறுத்து' : 'குரல் இயக்கு')
                : (_ttsOn ? 'Mute voice' : 'Unmute voice'),
            icon: Icon(_ttsOn ? Icons.volume_up : Icons.volume_off),
            onPressed: () {
              setState(() => _ttsOn = !_ttsOn);
              _voiceService.setTtsEnabled(_ttsOn);
            },
          ),
          IconButton(
            tooltip: ta ? 'வெளியேறு' : 'Logout',
            icon: const Icon(Icons.logout),
            onPressed: () async {
              if (_isRecording) {
                await _voiceService.stopRecording();
                if (mounted) setState(() => _isRecording = false);
              }
              await _voiceService.stopSpeaking();
              chat.reset();
              await auth.logout();
            },
          ),
        ],
      ),
      body: Column(
        children: [
          if (chat.profile != null)
            _ProfileSummaryBar(profile: chat.profile!, language: chat.language),
          _MicDeviceBar(
            deviceLabel: _voiceService.selectedDeviceLabel,
            language: chat.language,
            onTap: _isRecording ? null : _showMicPicker,
          ),
          if (chat.voiceStage != VoiceInteractionStage.idle)
            _VoiceStatusBanner(
              stage: chat.voiceStage,
              language: chat.language,
              onStopSpeaking: () async {
                await _voiceService.stopSpeaking();
                if (mounted) chat.setVoiceStage(VoiceInteractionStage.idle);
              },
            ),
          if (chat.error != null)
            MaterialBanner(
              content: Text(chat.error!),
              actions: [
                TextButton(
                  onPressed: () => chat.initChat(
                    userEmail: auth.userEmail,
                    userName: auth.userName,
                  ),
                  child: Text(ta ? 'மீண்டும் முயற்சி' : 'Retry'),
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
                    onJobDetailsTap: (jobId) => _sendTypedMessage(
                      ta ? 'வேலை $jobId விவரம்' : 'Show job details for $jobId',
                    ),
                    onJobApplyTap: (jobId) => _sendTypedMessage(
                      ta ? 'வேலை $jobId apply செய்யவும்' : 'Apply to job $jobId',
                    ),
                    onApplyAllTap: () => _sendTypedMessage(
                      ta ? 'apply pannunga' : 'apply',
                    ),
                    onConfirmYes: () => _sendTypedMessage(ta ? 'ஆம்' : 'yes'),
                    onConfirmNo: () => _sendTypedMessage(ta ? 'இல்லை' : 'no'),
                  );
                }
                final msg = chat.messages[index];
                return _ChatBubble(
                  message: msg,
                  onSpeak: () async {
                    if (_voiceService.isSpeaking &&
                        _voiceService.currentSpeakingText ==
                            msg.messageText.trim()) {
                      await _voiceService.stopSpeaking();
                      if (mounted &&
                          chat.voiceStage == VoiceInteractionStage.speaking) {
                        chat.setVoiceStage(VoiceInteractionStage.idle);
                      }
                    } else {
                      if (mounted) {
                        chat.setVoiceStage(VoiceInteractionStage.speaking);
                      }
                      await _voiceService.speak(msg.messageText, msg.language);
                      if (mounted &&
                          !_isRecording &&
                          chat.voiceStage == VoiceInteractionStage.speaking) {
                        chat.setVoiceStage(VoiceInteractionStage.idle);
                      }
                    }
                  },
                );
              },
            ),
          ),
          if (chat.isLoading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 4),
              child: LinearProgressIndicator(minHeight: 2),
            ),
          _InputBar(
            controller: _textController,
            isRecording: _isRecording,
            isLoading: chat.isLoading,
            language: chat.language,
            onToggleMic: _toggleMic,
            onSend: () => _sendTypedMessage(_textController.text),
          ),
        ],
      ),
    );
  }
}

class _MicDeviceBar extends StatelessWidget {
  final String deviceLabel;
  final String language;
  final VoidCallback? onTap;

  const _MicDeviceBar({
    required this.deviceLabel,
    required this.language,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final ta = language == 'ta';
    final isHeadset = deviceLabel.toLowerCase().contains('head') ||
        deviceLabel.toLowerCase().contains('bluetooth');
    return InkWell(
      onTap: onTap,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
        color: Colors.grey.shade100,
        child: Row(
          children: [
            Icon(
              isHeadset ? Icons.headset_mic : Icons.mic_none,
              size: 16,
              color: Colors.teal.shade700,
            ),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                ta ? 'மைக்: $deviceLabel' : 'Mic: $deviceLabel',
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 12, color: Colors.grey.shade800),
              ),
            ),
            Text(
              ta ? 'மாற்று' : 'Switch',
              style: TextStyle(
                fontSize: 12,
                color: Colors.teal.shade700,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _VoiceStatusBanner extends StatelessWidget {
  final VoiceInteractionStage stage;
  final String language;
  final VoidCallback? onStopSpeaking;

  const _VoiceStatusBanner({
    required this.stage,
    required this.language,
    this.onStopSpeaking,
  });

  @override
  Widget build(BuildContext context) {
    final ta = language == 'ta';
    late final String label;
    late final IconData icon;
    late final Color color;

    switch (stage) {
      case VoiceInteractionStage.listening:
        label = ta
            ? 'கேட்கிறேன்... (நிறுத்த மைக்கை அழுத்தவும்)'
            : 'Listening... (Tap mic to stop & send)';
        icon = Icons.graphic_eq;
        color = Colors.red.shade700;
        break;
      case VoiceInteractionStage.analysing:
        label = ta
            ? 'குரலை ஆய்வு செய்கிறேன்...'
            : 'Analysing voice with Whisper...';
        icon = Icons.psychology;
        color = Colors.teal.shade700;
        break;
      case VoiceInteractionStage.searching:
        label = ta ? 'வேலைகளைத் தேடுகிறேன்...' : 'Searching matching jobs...';
        icon = Icons.work_outline;
        color = Colors.teal.shade800;
        break;
      case VoiceInteractionStage.speaking:
        label = ta ? 'பதில் கூறுகிறேன்...' : 'Speaking response...';
        icon = Icons.volume_up;
        color = Colors.teal.shade600;
        break;
      case VoiceInteractionStage.idle:
        return const SizedBox.shrink();
    }

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      color: color.withValues(alpha: 0.1),
      child: Row(
        children: [
          Icon(icon, size: 18, color: color),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                color: color,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
          ),
          if (stage == VoiceInteractionStage.speaking && onStopSpeaking != null)
            TextButton.icon(
              onPressed: onStopSpeaking,
              icon: const Icon(Icons.stop_circle_outlined, size: 16),
              label: Text(ta ? 'நிறுத்து' : 'Stop'),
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
  final void Function(int jobId) onJobDetailsTap;
  final void Function(int jobId) onJobApplyTap;
  final VoidCallback onApplyAllTap;
  final VoidCallback onConfirmYes;
  final VoidCallback onConfirmNo;

  const _SuggestedJobsInChat({
    required this.jobs,
    required this.language,
    required this.awaitingConfirmation,
    required this.onJobDetailsTap,
    required this.onJobApplyTap,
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
                ? 'உங்களுக்கான ${jobs.length} பொருத்தமான வேலைகள்'
                : (jobs.length == 5
                    ? 'Top 5 Suggested Jobs For You'
                    : '${jobs.length} Suggested ${jobs.length == 1 ? 'Job' : 'Jobs'} For You'),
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
                              '${job.title} (#${job.id})',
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
                                  : (ta
                                      ? '${job.matchScore}% பொருத்தம்'
                                      : '${job.matchScore}% match'),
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
                        ta
                            ? '₹${job.salaryMin} - ₹${job.salaryMax}/மாதம் • ${job.minExperience}'
                            : '₹${job.salaryMin} - ₹${job.salaryMax}/mo • ${job.minExperience}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w500,
                          fontSize: 13,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        ta
                            ? 'திறன்கள்: ${job.requiredSkills}'
                            : 'Skills: ${job.requiredSkills}',
                        style: TextStyle(
                          color: Colors.grey.shade600,
                          fontSize: 12,
                        ),
                      ),
                      if (job.matchExplanation != null &&
                          job.matchExplanation!.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(
                          ta
                              ? 'பொருத்தம்: ${job.matchExplanation}'
                              : 'Match: ${job.matchExplanation}',
                          style: TextStyle(
                            color: Colors.teal.shade800,
                            fontSize: 12,
                            fontStyle: FontStyle.italic,
                          ),
                        ),
                      ],
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          OutlinedButton.icon(
                            onPressed: () => onJobDetailsTap(job.id),
                            icon: const Icon(Icons.info_outline, size: 16),
                            label: Text(ta ? 'விவரம்' : 'Details'),
                          ),
                          const SizedBox(width: 8),
                          FilledButton.tonalIcon(
                            onPressed: job.alreadyApplied
                                ? null
                                : () => onJobApplyTap(job.id),
                            icon: Icon(
                              job.alreadyApplied
                                  ? Icons.check
                                  : Icons.send_outlined,
                              size: 16,
                            ),
                            label: Text(
                              job.alreadyApplied
                                  ? (ta ? 'விண்ணப்பிக்கப்பட்டது' : 'Applied')
                                  : (ta ? 'விண்ணப்பி' : 'Apply'),
                            ),
                          ),
                        ],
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
  final String language;

  const _ProfileSummaryBar({required this.profile, required this.language});

  @override
  Widget build(BuildContext context) {
    final ta = language == 'ta';
    final chips = <String>[
      if (profile.role != null) (ta ? 'பதவி: ${profile.role}' : 'Role: ${profile.role}'),
      if (profile.city != null) (ta ? 'நகரம்: ${profile.city}' : 'City: ${profile.city}'),
      if (profile.skills != null) (ta ? 'திறன்கள்: ${profile.skills}' : 'Skills: ${profile.skills}'),
      if (profile.experience != null) (ta ? 'அனுபவம்: ${profile.experience}' : 'Exp: ${profile.experience}'),
      if (profile.shift != null) (ta ? 'நேரம்: ${profile.shift}' : 'Shift: ${profile.shift}'),
      if (profile.expectedSalary != null) (ta ? 'சம்பளம்: ₹${profile.expectedSalary}' : 'Salary: ₹${profile.expectedSalary}'),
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
  final bool isRecording;
  final bool isLoading;
  final String language;
  final VoidCallback onToggleMic;
  final VoidCallback onSend;

  const _InputBar({
    required this.controller,
    required this.isRecording,
    required this.isLoading,
    required this.language,
    required this.onToggleMic,
    required this.onSend,
  });

  @override
  Widget build(BuildContext context) {
    final ta = language == 'ta';
    return SafeArea(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: Theme.of(context).scaffoldBackgroundColor,
          border: Border(top: BorderSide(color: Colors.grey.shade300)),
        ),
        child: Row(
          children: [
            AnimatedContainer(
              duration: const Duration(milliseconds: 200),
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: isRecording ? Colors.red : Colors.teal,
                boxShadow: isRecording
                    ? [
                        BoxShadow(
                          color: Colors.red.withValues(alpha: 0.4),
                          blurRadius: 10,
                          spreadRadius: 2,
                        )
                      ]
                    : null,
              ),
              child: IconButton(
                tooltip: isRecording
                    ? (ta ? 'பதிவை நிறுத்தவும்' : 'Stop recording')
                    : (ta ? 'பேச அழுத்தவும்' : 'Tap to speak (EN / தமிழ்)'),
                icon: Icon(
                  isRecording ? Icons.stop_rounded : Icons.mic,
                  color: Colors.white,
                ),
                onPressed: isLoading ? null : onToggleMic,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextField(
                controller: controller,
                enabled: !isRecording && !isLoading,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => onSend(),
                    decoration: InputDecoration(
                  hintText: isRecording
                      ? (ta
                          ? 'பேசுங்கள்... (நிறுத்த மைக்கை அழுத்தவும்)'
                          : 'Listening... tap mic to stop')
                      : (ta
                          ? 'தட்டச்சு செய்யவும் அல்லது மைக்கில் பேசவும்...'
                          : 'Type a message or tap mic to speak...'),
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
              onPressed: (isLoading || isRecording) ? null : onSend,
            ),
          ],
        ),
      ),
    );
  }
}
