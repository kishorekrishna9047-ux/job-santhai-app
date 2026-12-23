import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/dashboard_models.dart';
import '../providers/chat_provider.dart';
import '../providers/dashboard_provider.dart';

class DashboardScreen extends StatefulWidget {
  final VoidCallback onExploreBot;

  const DashboardScreen({super.key, required this.onExploreBot});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<DashboardProvider>().loadDashboard();
    });
  }

  String _formatDate(String? iso) {
    if (iso == null || iso.isEmpty) return '-';
    return iso.split('T').first;
  }

  (String, Color, Color) _statusStyle(String status, bool ta) {
    switch (status.toUpperCase()) {
      case 'SELECTED':
        return (
          ta ? 'தேர்ந்தெடுக்கப்பட்டது' : 'Selected',
          Colors.green.shade100,
          Colors.green.shade900
        );
      case 'SHORTLISTED':
        return (
          ta ? 'முன்னுரிமைப் பட்டியல்' : 'Shortlisted',
          Colors.blue.shade100,
          Colors.blue.shade900
        );
      case 'INTERVIEW_SCHEDULED':
      case 'INTERVIEW SCHEDULED':
        return (
          ta ? 'நேர்காணல்' : 'Interview Scheduled',
          Colors.purple.shade100,
          Colors.purple.shade900
        );
      case 'UNDER_REVIEW':
      case 'UNDER REVIEW':
        return (
          ta ? 'பரிசீலனையில்' : 'Under Review',
          Colors.amber.shade100,
          Colors.amber.shade900
        );
      case 'REJECTED':
        return (
          ta ? 'நிராகரிக்கப்பட்டது' : 'Rejected',
          Colors.red.shade100,
          Colors.red.shade900
        );
      case 'PENDING':
        return (
          ta ? 'நிலுவையில்' : 'Pending',
          Colors.orange.shade100,
          Colors.orange.shade900
        );
      default:
        return (
          ta ? 'விண்ணப்பிக்கப்பட்டது' : 'Applied',
          Colors.teal.shade100,
          Colors.teal.shade900
        );
    }
  }

  void _showDetails(AppliedJobItem item, bool ta) {
    final (label, bg, fg) = _statusStyle(item.status, ta);
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      item.title,
                      style: Theme.of(ctx).textTheme.titleLarge?.copyWith(
                            fontWeight: FontWeight.bold,
                          ),
                    ),
                  ),
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: bg,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      label,
                      style: TextStyle(
                        color: fg,
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${item.company} • ${item.city}',
                style: TextStyle(color: Colors.grey.shade700, fontSize: 15),
              ),
              const SizedBox(height: 12),
              Text(
                ta
                    ? 'சம்பளம்: ₹${item.salaryMin} - ₹${item.salaryMax}/மாதம்'
                    : 'Salary: ₹${item.salaryMin} - ₹${item.salaryMax}/mo',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 4),
              Text(
                ta
                    ? 'பணி நேரம்: ${item.shift} • அனுபவம்: ${item.minExperience}'
                    : 'Shift: ${item.shift} • Experience: ${item.minExperience}',
              ),
              const SizedBox(height: 4),
              Text(
                ta
                    ? 'திறன்கள்: ${item.requiredSkills}'
                    : 'Skills: ${item.requiredSkills}',
              ),
              const SizedBox(height: 4),
              Text(
                ta
                    ? 'விண்ணப்பித்த தேதி: ${_formatDate(item.appliedAt)}'
                    : 'Applied On: ${_formatDate(item.appliedAt)}',
              ),
              const SizedBox(height: 12),
              Text(
                item.description,
                style: TextStyle(color: Colors.grey.shade800),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: Text(ta ? 'மூடு' : 'Close'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final dash = context.watch<DashboardProvider>();
    final ta = context.watch<ChatProvider>().language == 'ta';
    final apps = dash.filteredApplications;

    final filters = [
      ('ALL', ta ? 'அனைத்தும்' : 'All'),
      ('PENDING', ta ? 'நிலுவையில்' : 'Pending'),
      ('SHORTLISTED', ta ? 'முன்னுரிமை' : 'Shortlisted'),
      ('SELECTED', ta ? 'தேர்வு' : 'Selected'),
      ('REJECTED', ta ? 'நிராகரிப்பு' : 'Rejected'),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Text(ta ? 'விண்ணப்பப் பலகை' : 'Candidate Dashboard'),
        actions: [
          IconButton(
            tooltip: ta ? 'புதுப்பி' : 'Refresh',
            icon: const Icon(Icons.refresh),
            onPressed: dash.isLoading ? null : () => dash.loadDashboard(),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => dash.loadDashboard(),
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (dash.error != null)
              Card(
                color: Colors.red.shade50,
                child: ListTile(
                  leading: Icon(Icons.error_outline, color: Colors.red.shade700),
                  title: Text(dash.error!),
                  trailing: TextButton(
                    onPressed: () => dash.loadDashboard(),
                    child: Text(ta ? 'மீண்டும்' : 'Retry'),
                  ),
                ),
              ),
            LayoutBuilder(
              builder: (context, constraints) {
                final cols = constraints.maxWidth > 700 ? 4 : 2;
                return GridView.count(
                  crossAxisCount: cols,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  mainAxisSpacing: 10,
                  crossAxisSpacing: 10,
                  childAspectRatio: cols == 4 ? 1.8 : 1.7,
                  children: [
                    _SummaryCard(
                      title: ta ? 'மொத்த விண்ணப்பம்' : 'Total Applications',
                      value: dash.summary.total,
                      color: Colors.teal,
                      icon: Icons.work_history_outlined,
                    ),
                    _SummaryCard(
                      title: ta ? 'தேர்ந்தெடுக்கப்பட்டவை' : 'Selected',
                      value: dash.summary.selected,
                      color: Colors.green,
                      icon: Icons.check_circle_outline,
                    ),
                    _SummaryCard(
                      title: ta ? 'நிலுவையில்' : 'Pending',
                      value: dash.summary.pending,
                      color: Colors.orange,
                      icon: Icons.hourglass_bottom,
                    ),
                    _SummaryCard(
                      title: ta ? 'நிராகரிக்கப்பட்டவை' : 'Rejected',
                      value: dash.summary.rejected,
                      color: Colors.red,
                      icon: Icons.cancel_outlined,
                    ),
                  ],
                );
              },
            ),
            const SizedBox(height: 16),
            Text(
              ta ? 'விண்ணப்பித்த வேலைகள்' : 'Applied Jobs',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            const SizedBox(height: 8),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: filters.map((f) {
                  final selected = dash.selectedFilter == f.$1;
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(f.$2),
                      selected: selected,
                      onSelected: (_) => dash.setFilter(f.$1),
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 12),
            if (dash.isLoading)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (apps.isEmpty)
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    children: [
                      Icon(Icons.work_off_outlined,
                          size: 48, color: Colors.teal.shade300),
                      const SizedBox(height: 12),
                      Text(
                        ta
                            ? 'நீங்கள் இன்னும் எந்த வேலைக்கும் விண்ணப்பிக்கவில்லை. JobSanthai AI உதவியாளர் மூலம் வேலைகளைத் தேடுங்கள்.'
                            : "You haven't applied for any jobs yet. Explore jobs using JobSanthai AI Bot.",
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.bodyLarge,
                      ),
                      const SizedBox(height: 16),
                      FilledButton.icon(
                        onPressed: widget.onExploreBot,
                        icon: const Icon(Icons.smart_toy_outlined),
                        label: Text(
                            ta ? 'AI உதவியாளருக்குச் செல்' : 'Go to AI Bot'),
                      ),
                    ],
                  ),
                ),
              )
            else
              ...apps.map((item) {
                final (label, bg, fg) = _statusStyle(item.status, ta);
                return Card(
                  margin: const EdgeInsets.only(bottom: 10),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: () => _showDetails(item, ta),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  item.title,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 16,
                                  ),
                                ),
                              ),
                              Container(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 10, vertical: 4),
                                decoration: BoxDecoration(
                                  color: bg,
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Text(
                                  label,
                                  style: TextStyle(
                                    color: fg,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(
                            '${item.company} • ${item.city}',
                            style: TextStyle(color: Colors.grey.shade700),
                          ),
                          const SizedBox(height: 6),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                '₹${item.salaryMin} - ₹${item.salaryMax}/mo',
                                style: const TextStyle(fontWeight: FontWeight.w500),
                              ),
                              Text(
                                ta
                                    ? 'தேதி: ${_formatDate(item.appliedAt)}'
                                    : 'Applied: ${_formatDate(item.appliedAt)}',
                                style: TextStyle(
                                  color: Colors.grey.shade600,
                                  fontSize: 12,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}

class _SummaryCard extends StatelessWidget {
  final String title;
  final int value;
  final MaterialColor color;
  final IconData icon;

  const _SummaryCard({
    required this.title,
    required this.value,
    required this.color,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      color: color.shade50,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Icon(icon, color: color.shade700, size: 22),
                Text(
                  '$value',
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: color.shade900,
                      ),
                ),
              ],
            ),
            Text(
              title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: color.shade900,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
