import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../core/token_storage.dart';
import '../providers/auth_provider.dart';
import '../providers/chat_provider.dart';
import '../providers/dashboard_provider.dart';
import '../services/dashboard_service.dart';
import '../services/voice_service.dart';

class SettingsScreen extends StatefulWidget {
  final VoiceService voiceService;

  const SettingsScreen({super.key, required this.voiceService});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final TokenStorage _storage = TokenStorage();
  late final DashboardService _dashboardService;

  String _mobile = '';
  bool _notificationsEnabled = true;
  bool _testingMic = false;
  String? _micTestStatus;

  @override
  void initState() {
    super.initState();
    _dashboardService = DashboardService(tokenStorage: _storage);
    _loadPrefs();
  }

  Future<void> _loadPrefs() async {
    final mobile = (await _storage.getMobile()) ?? '';
    final notif = await _storage.getNotificationsEnabled();
    await widget.voiceService.refreshInputDevices();
    if (!mounted) return;
    setState(() {
      _mobile = mobile;
      _notificationsEnabled = notif;
    });
  }

  Future<void> _editProfile(bool ta) async {
    final auth = context.read<AuthProvider>();
    final nameCtrl = TextEditingController(text: auth.userName ?? '');
    final mobileCtrl = TextEditingController(text: _mobile);

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(ta ? 'சுயவிவரத்தைத் திருத்து' : 'Edit Profile'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: nameCtrl,
              decoration: InputDecoration(
                labelText: ta ? 'முழு பெயர்' : 'Full Name',
                border: const OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: mobileCtrl,
              keyboardType: TextInputType.phone,
              decoration: InputDecoration(
                labelText: ta ? 'மொபைல் எண்' : 'Mobile Number',
                border: const OutlineInputBorder(),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: Text(ta ? 'ரத்து' : 'Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(ta ? 'சேமி' : 'Save'),
          ),
        ],
      ),
    );

    if (saved == true && mounted) {
      final newName = nameCtrl.text.trim();
      final newMobile = mobileCtrl.text.trim();
      if (newName.isNotEmpty) {
        try {
          await _dashboardService.updateMyProfile(name: newName);
        } catch (_) {}
        await auth.updateUserName(newName);
      }
      await _storage.saveMobile(newMobile);
      if (mounted) {
        setState(() => _mobile = newMobile);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
                ta ? 'சுயவிவரம் சேமிக்கப்பட்டது' : 'Profile updated successfully'),
          ),
        );
      }
    }
    nameCtrl.dispose();
    mobileCtrl.dispose();
  }

  Future<void> _setLanguage(String lang) async {
    final chat = context.read<ChatProvider>();
    final auth = context.read<AuthProvider>();
    if (chat.language == lang) return;

    await chat.setLanguage(lang);
    await auth.updatePreferredLanguage(lang);
    try {
      await _dashboardService.updateMyProfile(preferredLanguage: lang);
    } catch (_) {}
  }

  Future<void> _testMicrophone(bool ta) async {
    if (_testingMic) return;
    setState(() {
      _testingMic = true;
      _micTestStatus = ta
          ? '2 விநாடிகள் மைக்ரோஃபோன் சோதனை...'
          : 'Recording 2s microphone test...';
    });

    final err = await widget.voiceService.startRecording();
    if (err != null) {
      if (mounted) {
        setState(() {
          _testingMic = false;
          _micTestStatus = err;
        });
      }
      return;
    }

    await Future<void>.delayed(const Duration(seconds: 2));
    final audio = await widget.voiceService.stopRecording();
    if (!mounted) return;
    setState(() {
      _testingMic = false;
      if (audio != null && audio.bytes.isNotEmpty) {
        _micTestStatus = ta
            ? 'மைக்ரோஃபோன் நன்றாக வேலை செய்கிறது (${audio.bytes.length} bytes).'
            : 'Microphone working (${audio.bytes.length} bytes captured).';
      } else {
        _micTestStatus = ta
            ? 'ஒலி பதிவு செய்யப்படவில்லை. மைக்ரோஃபோனைச் சரிபார்க்கவும்.'
            : 'No audio captured. Check microphone permissions/device.';
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final chat = context.watch<ChatProvider>();
    final dash = context.read<DashboardProvider>();
    final ta = chat.language == 'ta';
    final devices = widget.voiceService.inputDevices;

    return Scaffold(
      appBar: AppBar(
        title: Text(ta ? 'அமைப்புகள்' : 'Settings'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _SectionTitle(ta ? 'சுயவிவர அமைப்புகள்' : 'Profile Settings'),
          Card(
            child: Column(
              children: [
                ListTile(
                  leading: const CircleAvatar(
                    backgroundColor: Colors.teal,
                    child: Icon(Icons.person, color: Colors.white),
                  ),
                  title: Text(auth.userName ?? 'JobSanthai User'),
                  subtitle: Text(
                    '${auth.userEmail ?? ''}${_mobile.isNotEmpty ? '\n$_mobile' : ''}',
                  ),
                  trailing: OutlinedButton.icon(
                    onPressed: () => _editProfile(ta),
                    icon: const Icon(Icons.edit, size: 16),
                    label: Text(ta ? 'திருத்து' : 'Edit'),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          _SectionTitle(ta ? 'மொழி அமைப்புகள்' : 'Language Settings'),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'en', label: Text('English')),
                  ButtonSegment(value: 'ta', label: Text('தமிழ்')),
                ],
                selected: {chat.language == 'ta' ? 'ta' : 'en'},
                onSelectionChanged: (sel) => _setLanguage(sel.first),
              ),
            ),
          ),
          const SizedBox(height: 16),
          _SectionTitle(ta ? 'குரல் & மைக்ரோஃபோன்' : 'Voice & Microphone'),
          Card(
            child: Column(
              children: [
                SwitchListTile(
                  title: Text(ta ? 'AI குரல் பதில்' : 'AI Voice Responses (TTS)'),
                  value: widget.voiceService.ttsEnabled,
                  onChanged: (val) {
                    setState(() => widget.voiceService.setTtsEnabled(val));
                  },
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.headset_mic, color: Colors.teal),
                  title: Text(ta ? 'தேர்ந்தெடுக்கப்பட்ட மைக்' : 'Selected Microphone'),
                  subtitle: Text(widget.voiceService.selectedDeviceLabel),
                  trailing: IconButton(
                    icon: const Icon(Icons.refresh),
                    onPressed: () async {
                      await widget.voiceService.refreshInputDevices();
                      if (mounted) setState(() {});
                    },
                  ),
                ),
                if (devices.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    child: DropdownButtonFormField<String>(
                      initialValue: widget.voiceService.selectedDevice?.id ??
                          devices.first.id,
                      isExpanded: true,
                      decoration: InputDecoration(
                        labelText: ta ? 'மைக் சாதனம்' : 'Input Device',
                        border: const OutlineInputBorder(),
                      ),
                      items: devices
                          .map((d) => DropdownMenuItem(
                                value: d.id,
                                child: Text(
                                  d.label.isNotEmpty
                                      ? d.label
                                      : 'Default Microphone',
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ))
                          .toList(),
                      onChanged: (id) {
                        final match =
                            devices.where((d) => d.id == id).firstOrNull;
                        setState(() => widget.voiceService.selectInputDevice(match));
                      },
                    ),
                  ),
                Padding(
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed:
                              _testingMic ? null : () => _testMicrophone(ta),
                          icon: const Icon(Icons.mic),
                          label: Text(ta ? 'மைக் சோதனை' : 'Test Mic'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: FilledButton.icon(
                          onPressed: () {
                            final sample = ta
                                ? 'வணக்கம்! JobSanthai தமிழ் மற்றும் English குரல் சோதனை.'
                                : 'Hello! JobSanthai English and தமிழ் voice test.';
                            widget.voiceService.speak(sample, chat.language);
                          },
                          icon: const Icon(Icons.volume_up),
                          label: Text(ta ? 'குரல் சோதனை' : 'Test AI Voice'),
                        ),
                      ),
                    ],
                  ),
                ),
                if (_micTestStatus != null)
                  Padding(
                    padding:
                        const EdgeInsets.only(left: 16, right: 16, bottom: 12),
                    child: Text(
                      _micTestStatus!,
                      style: TextStyle(
                          color: Colors.teal.shade800,
                          fontWeight: FontWeight.w500),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          _SectionTitle(ta ? 'விருப்பங்கள் & கணக்கு' : 'Preferences & Account'),
          Card(
            child: Column(
              children: [
                SwitchListTile(
                  title: Text(ta ? 'வேலை அறிவிப்புகள்' : 'Job Notifications'),
                  value: _notificationsEnabled,
                  onChanged: (val) async {
                    await _storage.saveNotificationsEnabled(val);
                    if (mounted) setState(() => _notificationsEnabled = val);
                  },
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.logout, color: Colors.red),
                  title: Text(
                    ta ? 'வெளியேறு (Logout)' : 'Logout',
                    style: const TextStyle(
                        color: Colors.red, fontWeight: FontWeight.w600),
                  ),
                  onTap: () async {
                    await widget.voiceService.stopSpeaking();
                    chat.reset();
                    dash.reset();
                    await auth.logout();
                  },
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  final String text;
  const _SectionTitle(this.text);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6, left: 4),
      child: Text(
        text,
        style: Theme.of(context).textTheme.titleSmall?.copyWith(
              fontWeight: FontWeight.bold,
              color: Colors.teal.shade900,
            ),
      ),
    );
  }
}
