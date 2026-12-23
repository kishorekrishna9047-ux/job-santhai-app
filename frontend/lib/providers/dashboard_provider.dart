import 'package:flutter/foundation.dart';
import '../models/dashboard_models.dart';
import '../services/api_client.dart';
import '../services/dashboard_service.dart';

class DashboardProvider extends ChangeNotifier {
  final DashboardService _service;

  bool _isLoading = false;
  String? _error;
  String _selectedFilter = 'ALL';
  ApplicationSummary _summary = ApplicationSummary.empty();
  List<AppliedJobItem> _applications = [];

  DashboardProvider({required DashboardService service}) : _service = service;

  bool get isLoading => _isLoading;
  String? get error => _error;
  String get selectedFilter => _selectedFilter;
  ApplicationSummary get summary => _summary;

  List<AppliedJobItem> get filteredApplications {
    if (_selectedFilter == 'ALL') return _applications;
    if (_selectedFilter == 'PENDING') {
      return _applications
          .where((a) =>
              a.status == 'PENDING' ||
              a.status == 'APPLIED' ||
              a.status == 'UNDER_REVIEW' ||
              a.status == 'UNDER REVIEW' ||
              a.status == 'INTERVIEW_SCHEDULED' ||
              a.status == 'INTERVIEW SCHEDULED')
          .toList();
    }
    return _applications.where((a) => a.status == _selectedFilter).toList();
  }

  void setFilter(String filter) {
    _selectedFilter = filter;
    notifyListeners();
  }

  Future<void> loadDashboard() async {
    _isLoading = true;
    _error = null;
    notifyListeners();

    try {
      final data = await _service.fetchMyApplications();
      _summary = data.summary;
      _applications = data.applications;
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  void reset() {
    _summary = ApplicationSummary.empty();
    _applications = [];
    _selectedFilter = 'ALL';
    _error = null;
    notifyListeners();
  }
}
