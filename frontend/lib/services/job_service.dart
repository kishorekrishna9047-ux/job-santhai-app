import '../models/job_models.dart';
import 'api_client.dart';

class JobService {
  final ApiClient _client;

  JobService(this._client);

  Future<List<SuggestedJobModel>> getSuggestedJobs() async {
    final res = await _client.dio.get('/api/jobs/suggested');
    final list = (res.data as List<dynamic>?) ?? [];
    return list
        .map((e) => SuggestedJobModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<ApplyAllResponseModel> applyAll({
    required List<int> jobIds,
    required String language,
  }) async {
    final res = await _client.dio.post(
      '/api/applications/apply-all',
      data: {
        'jobIds': jobIds,
        'language': language,
      },
    );
    return ApplyAllResponseModel.fromJson(res.data as Map<String, dynamic>);
  }
}
